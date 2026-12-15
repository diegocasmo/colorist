#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <thread>
#include <vector>

using Pixel = float __attribute__((ext_vector_type(4)));
using std::vector;
namespace fs = std::filesystem;

static float unit(float x) {
    return std::clamp(x, 0.f, 1.f);
}

static float ramp(float lo, float hi, float x) {
    float t = unit((x - lo) / (hi - lo));
    return t * t * (3 - 2 * t);
}

struct Table {
    int step;
    vector<Pixel> data;
    vector<int> low;
    vector<float> fraction;

    explicit Table(int n) : step(n), data(n*n*n), low(65536), fraction(65536) {
        for (int i = 0; i < 65536; ++i) {
            float x = i * ((n - 1) / 65535.f);
            low[i] = std::min(n - 2, int(x));
            fraction[i] = x - low[i];
        }
    }

    void read(const fs::path& file) {
        std::ifstream stream(file, std::ios::binary);
        if (!stream.read(reinterpret_cast<char*>(data.data()), data.size() * sizeof(Pixel)))
            throw std::runtime_error("Incomplete table " + file.string());
    }

    Pixel sample(int r, int g, int b) const {
        const Pixel* base = &data[low[r] + step * (low[g] + step * low[b])];
        float x = fraction[r], y = fraction[g], z = fraction[b];
        int i = 1, j = step, k = step * step;
        // Tetrahedral interpolation follows the neutral diagonal exactly.
        if (x < y) { std::swap(x, y); std::swap(i, j); }
        if (y < z) { std::swap(y, z); std::swap(j, k); }
        if (x < y) { std::swap(x, y); std::swap(i, j); }
        Pixel a = base[0], d = base[i], e = base[i+j], f = base[i+j+k];
        return a + x*(d-a) + y*(e-d) + z*(f-e);
    }
};

struct Range {
    float a, b, c, d;

    void read(std::istream& in) { in >> a >> b >> c >> d; }
    float weight(float x) const { return ramp(a, b, x) * (1 - ramp(c, d, x)); }
};

struct Window {
    bool invert, keyed, byColor;
    float feather, gain, saturation;
    Pixel tint = {};
    Range luma, chroma;
    vector<float> xs, ys;

    Window(std::istream& in, int width, int height) : xs(width), ys(height) {
        bool ellipse;
        float x, y, u, v, r, g, b;
        in >> ellipse >> x >> y >> u >> v >> feather >> invert >> keyed >> byColor
           >> gain >> saturation >> r >> g >> b;
        tint = Pixel{r, g, b, 0};
        luma.read(in);
        chroma.read(in);
        auto coordinate = [=](float t, float axis) {
            return ellipse ? (t * t) / (axis * axis) : t * axis / (u*u + v*v);
        };
        for (int i = 0; i < width; ++i) xs[i] = coordinate((i + .5f) / width - x, u);
        for (int j = 0; j < height; ++j) ys[j] = coordinate((j + .5f) / height - y, v);
    }

    float weight(int x, int y, float level, float color, float key) const {
        float d = xs[x] + ys[y];
        if (invert ? d <= feather : d >= 1) return 0;
        float w = ramp(feather, 1, d);
        if (!invert) w = 1 - w;
        if (keyed) w *= key;
        if (byColor) w *= chroma.weight(color);
        return w * luma.weight(level);
    }
};

static Pixel finish(Pixel p, int x, int y, const vector<Window>& windows) {
    if (windows.empty()) return p;
    const float Y = .2126f*p.x + .7152f*p.y + .0722f*p.z;
    const float C = std::max({p.x,p.y,p.z}) - std::min({p.x,p.y,p.z});
    float gain = 1, sat = 1;
    Pixel tint = {};
    // Qualify every window on the same image. A lift cannot switch a later key on or off.
    for (const auto& window: windows) {
        float amount = window.weight(x, y, Y, C, p.w);
        gain *= 1 + amount * window.gain;
        sat *= 1 + amount * window.saturation;
        tint += window.tint * amount;
    }
    float level = Y + std::max(0.f, Y - .025f) * (gain - 1);
    Pixel color = (p - Y) * (sat * gain) + tint;
    float lo = std::min({color.x, color.y, color.z});
    float hi = std::max({color.x, color.y, color.z});
    float limit = 1;
    if (level + lo < 0 && lo < 0) limit = -level/lo;
    if (level + hi > 1 && hi > 0) limit = std::min(limit, (1-level)/hi);
    return level + color * unit(limit);
}

static uint16_t code(float value) {
    return uint16_t(unit(value) * 65535.f + .5f);
}

static int process(int width, int height, const fs::path& plan, int jobs) {
    std::ifstream input(plan);
    input.exceptions(std::ios::badbit | std::ios::failbit);
    int n, count;
    input >> n >> count;
    if (n < 2 || n > 160 || count < 1 || jobs < 1 || width < 1 || height < 1)
        throw std::runtime_error("Invalid render dimensions or frame count");
    Table table(n);
    size_t pixels = size_t(width) * height;
    vector<uint16_t> frame(3 * pixels);
    int current = -1;
    for (int i = 0; i < count; ++i) {
        int index, number;
        input >> index >> number;
        if (index != current) {
            table.read(plan.parent_path() / (std::to_string(index) + ".table"));
            current = index;
        }
        vector<Window> windows;
        for (int w = 0; w < number; ++w) windows.emplace_back(input, width, height);
        if (std::fread(frame.data(), 2, frame.size(), stdin) != frame.size())
            throw std::runtime_error("Short video input at frame " + std::to_string(i));
        auto worker = [&](int t) {
            for (int y = height*t/jobs; y < height*(t+1)/jobs; ++y) {
                for (int x = 0; x < width; ++x) {
                    size_t pos = size_t(y)*width + x;
                    auto& r = frame[pos + 2*pixels];
                    auto& g = frame[pos];
                    auto& b = frame[pos + pixels];
                    Pixel p = finish(table.sample(r,g,b), x, y, windows);
                    r = code(p.x);
                    g = code(p.y);
                    b = code(p.z);
                }
            }
        };
        vector<std::thread> pool;
        for (int t = 1; t < jobs; ++t) pool.emplace_back(worker, t);
        worker(0);
        for (auto& thread: pool) thread.join();
        if (std::fwrite(frame.data(), 2, frame.size(), stdout) != frame.size())
            throw std::runtime_error("Short video output");
    }
    if (std::getc(stdin) != EOF || std::ferror(stdin) || std::fflush(stdout))
        throw std::runtime_error("Extra video data or I/O failure");
    return 0;
}

int main(int argc, char** argv) {
    if (argc != 5) return 2;
    try {
        return process(std::stoi(argv[1]), std::stoi(argv[2]), argv[3], std::stoi(argv[4]));
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
