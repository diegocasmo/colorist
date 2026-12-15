"""Read the edited movie, preserve its presentation timeline and audit the export."""

from contextlib import ExitStack
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess


FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror"]
HLG = ("bt2020", "arib-std-b67", "bt2020nc", "tv")
SDR = ("bt709", "bt709", "bt709", "tv")
DECODE = "scale=in_color_matrix=bt2020:in_range=tv:out_range=pc,format=gbrp16le"
OUTPUT = ("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le,setsar=1,"
          "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv")
SDR_TAGS = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-color_range", "tv", "-chroma_sample_location", "left"]


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def probe(path, *options):
    cmd = ["ffprobe", "-v", "error", *options, "-of", "json", path]
    return json.loads(subprocess.check_output(cmd))


def pipeline(*commands, stdin=None, stdout=None):
    with ExitStack() as stack:
        children = []
        for i, command in enumerate(commands):
            output = stdout if i == len(commands) - 1 else subprocess.PIPE
            child = stack.enter_context(subprocess.Popen(command, stdin=stdin, stdout=output))
            if i:
                stdin.close()
            children.append(child)
            stdin = child.stdout
        codes = [p.wait() for p in reversed(children)]
        for p, status in zip(reversed(children), codes):
            if status:
                raise subprocess.CalledProcessError(status, p.args)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def tags(video):
    return tuple(video.get(f) for f in ("color_primaries", "color_transfer", "color_space", "color_range"))


def check_reference(source, movie):
    require(tags(movie.video) == SDR and movie.size == source.size and movie.rate == source.rate and
            movie.count == source.count and movie.duration == source.duration,
            "The SDR comparison must use the same edit, picture size and timeline")
    report = movie.path.with_suffix(".qc.json")
    if report.is_file():
        audit = json.loads(report.read_text())
        require(audit["source_sha256"] == digest(source.path), "This master belongs to a different edit")
        require(audit["sha256"] == digest(movie.path), "The comparison master has changed since inspection")


def raw_args(width, height, rate, fmt="gbrp16le"):
    return ["-f", "rawvideo", "-pixel_format", fmt, "-video_size", f"{width}x{height}",
            "-framerate", str(rate)]


def frame_expression(frames):
    # A long flat sum hits FFmpeg's expression depth limit during motion reviews.
    def expression(start, end):
        a, b = frames[start], frames[end - 1]
        if a == b:
            return f"eq(n,{a})"
        if b - a == end - start - 1:
            return f"between(n,{a},{b})"
        mid = (start + end) // 2
        return f"({expression(start, mid)}+{expression(mid, end)})"

    return expression(0, len(frames))


def select(frames):
    return f"select='{frame_expression(frames)}'"


@dataclass
class Movie:
    path: Path
    video: dict
    audio: list
    pts: list
    keyframes: set

    @property
    def rate(self):
        return Fraction(self.video["r_frame_rate"])

    @property
    def timescale(self):
        return Fraction(self.video["time_base"]).denominator

    @property
    def size(self):
        return self.video["width"], self.video["height"]

    @property
    def duration(self):
        return Fraction(self.video["duration_ts"], self.timescale)

    @property
    def count(self):
        return len(self.pts)

    @classmethod
    def open(cls, path, *, source=False):
        path = Path(path).resolve(strict=True)
        streams = probe(path, "-show_streams")["streams"]
        videos = [v for v in streams if v["codec_type"] == "video" and not v["disposition"]["attached_pic"]]
        audio = [v for v in streams if v["codec_type"] == "audio"]
        require(len(videos) == 1, "Expected one edited picture track")
        v = videos[0]
        require(v.get("start_pts") == 0 and Fraction(v["time_base"]).numerator == 1,
                "Expected an edit starting at zero with an integer media timescale")
        require(v.get("sample_aspect_ratio", "1:1") == "1:1" and
                not any(s.get("rotation") for s in v.get("side_data_list", [])),
                "Export the finished edit upright with square pixels")
        if source:
            require(tags(v) == HLG and v["pix_fmt"] in {"yuv420p10le", "yuv422p10le", "yuv444p10le"},
                    f"Expected limited-range 10-bit HLG BT.2020, got {v['pix_fmt']} {tags(v)}")
            require(v["width"] % 2 == 0 and v["height"] % 2 == 0, "Delivery requires even dimensions")
            require(v.get("field_order", "progressive") in ("progressive", "unknown"),
                    "Expected progressive footage")
        packets = probe(path, "-select_streams", str(v["index"]),
                        "-show_entries", "packet=pts,flags")["packets"]
        playable = sorted((p["pts"], p["flags"]) for p in packets if "D" not in p["flags"])
        require(bool(playable), "Video track contains no presented frames")
        result = cls(path, v, audio, [pts for pts, _ in playable],
                     {i for i, (_, flags) in enumerate(playable) if "K" in flags})
        step = Fraction(result.timescale, 1) / result.rate
        require(step.denominator == 1 and all(x == i * step for i, x in enumerate(result.pts)),
                "This edit is not constant frame rate. Refusing to retime it.")
        require(0 < v["duration_ts"] - result.pts[-1] <= step,
                "Unexpected edit list at the end of the movie")
        return result

    def input(self):
        return ["-threads", "6", "-i", self.path, "-map", f"0:{self.video['index']}"]

    def timing(self):
        last = self.pts[-1]
        tail = self.video["duration_ts"] - last
        args = ["-movie_timescale", str(self.timescale), "-video_track_timescale", str(self.timescale),
                "-fps_mode:v", "passthrough"]
        if tail != self.timescale / self.rate:
            # Short edits can stop inside the last picture. With B frames its packet can
            # arrive early, so key the duration to presentation time, never decode order.
            bsf = (f"setts=pts=PTS:dts=DTS:time_base=1/{self.timescale}:prescale=1:"
                   f"duration='if(eq(PTS,{last}),{tail},DURATION)'")
            args.extend(["-bsf:v", bsf])
        return args


def audio_fingerprint(movie, index):
    a = movie.audio[index]
    info = {k: a.get(k) for k in ("codec_name", "sample_fmt", "sample_rate", "channels",
                                  "channel_layout", "bits_per_sample", "time_base", "start_pts", "duration_ts")}
    # A payload hash cannot expose a gap followed by an equal overlap.
    timing = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", f"a:{index}",
                                      "-show_entries", "packet=pts,dts,duration,size", "-of", "csv=p=0",
                                      movie.path])
    info["packet_timing"] = hashlib.sha256(timing).hexdigest()
    for name, codec in (("packets", "copy"), ("samples", "pcm_s32le")):
        data = subprocess.check_output([*FFMPEG, "-i", movie.path, "-map", f"0:a:{index}",
                                        "-c:a", codec, "-f", "hash", "-hash", "sha256", "-"])
        info[name] = data.decode().strip().split("=")[1]
    return info


def verify(source, output, starts, *, evidence=None, expected_size=None):
    movie = Movie.open(output)
    v = movie.video
    require(movie.size == (expected_size or source.size), "Dimensions changed")
    require(movie.rate == source.rate and movie.timescale == source.timescale and
            movie.pts == source.pts and movie.duration == source.duration, "Picture timing changed")
    require(set(starts) <= movie.keyframes, "Missing keyframe at a cut")
    require(v["codec_name"] == "hevc" and v["profile"] == "Main 10" and v["codec_tag_string"] == "hvc1"
            and v["pix_fmt"] == "yuv420p10le" and tags(v) == SDR, "Incorrect 10-bit SDR picture format")
    require(not any("DOVI" in str(s) for s in v.get("side_data_list", [])), "Unexpected Dolby Vision data")
    require(len(movie.audio) == len(source.audio), "Audio track count changed")
    audio = [audio_fingerprint(source, i) for i in range(len(source.audio))]
    require(audio == [audio_fingerprint(movie, i) for i in range(len(movie.audio))],
            "Audio payload, samples, format or timing changed")
    decode = [*movie.input(), "-vf", "showinfo=checksum=0", "-f", "null", "-"]
    if evidence:
        decode = ["-threads", "6", "-i", movie.path, *evidence]
    log = subprocess.run([*FFMPEG, "-loglevel", "info", "-nostats", *decode],
                         stderr=subprocess.PIPE, text=True, check=True).stderr
    decoded = [int(x) for x in re.findall(r"\bn:\s*\d+ pts:\s*(-?\d+)", log)]
    require(decoded == source.pts, "Decoded presentation timestamps changed")
    expected = "color_range:tv color_space:bt709 color_primaries:bt709 color_trc:bt709"
    require(log.count(expected) == movie.count, "Decoded frame color tags changed")
    return {"sha256": digest(output), "size": list(movie.size), "frames": len(decoded),
            "rate": str(movie.rate), "duration": str(movie.duration), "tags": list(tags(v)),
            "cuts": starts, "audio": audio}
