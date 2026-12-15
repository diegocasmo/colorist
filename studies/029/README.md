# 029 / Blue Room

I chose **V3** for release. At the cut into take four, the guitar and denim used to jump forward together. The frets now catch the light while the leg stays in the background. V2 is close. The clearest differences are the shaded wrist at frame 1099 and the reflection under the thumb at 1267.

The 22 comparisons stay on this Mac in `studies/029/index.html`. Start with 08 for the four exports, 09 for the 4K details and 17 for the cuts. Numbers below refer to that gallery.

## Why the previous master worked

The old workflow estimated exposure from the blue light. I ran the measurement on the edit, then on each take. All five selected the same light blue reference. The blue level varied by a factor of 2.6 between angles. In take two, the rule multiplied red and green by 2.5. The shirt approached white. [Lamp measurements](lamp.csv) (Comparison 01)

I reconstructed the previous grade and removed corrections in stages. On 50 matched frames the reconstruction differed from the delivered file by an average of 0.13 points per RGB channel on a 100-point scale.

| Approach | Spread across face areas |
| --- | ---: |
| One lamp match for the film | 23.16 |
| Recalculate the lamp match per take | 44.21 |
| Previous master’s second take settings everywhere | 14.99 |
| Previous master’s individual take curves | 5.09 |
| Previous master as delivered, including local corrections | 2.76 |

The [working comparisons](experiments.csv) use the same source regions sampled every four frames. Spread is the highest take median minus the lowest, in encoded luma points. A smaller spread can still look worse.

Matching exposure to the shirt brought the shirt within 0.31 points across takes. The face still varied by 7.90 and the wood by 10.72. Fitting exposure to six areas together reduced the face spread to 4.93 but lost the shirt match. Take four needed a different curve for the midtones and highlights. (Comparison 13)

I retired automatic exposure based on a reference wall. The new workflow uses the previous master to compare revisions of the same edit. The evidence here covers one film in one room.

## What I kept

Five palettes put different parts of the frame first. Cobalt pulled my eye to the wall. Walnut brought the hand too close to the orange of the guitar. Jade took the blue rim toward green. Onyx made the room feel more violet. I chose a quieter blue, with warmth concentrated in the wood and skin. (Comparison 02)

Those treatments also changed contrast. I reran the comparison with only the target hue of the blue light changing. With the labels hidden I preferred A. D was close, but its blue rim drew my eye in the opening. C worked in the wide shots and looked too teal beside the fretting hand in take four. A was the setting already in V3. (Comparison 22)

I shuffled five contrast curves with the other settings fixed and reviewed all angles at three simulated display powers (1.961, 2.2 and 2.4). A and E were close. E softened the final shirt but dulled the light in close-ups. B made the shirt compete with the face. C and D lost depth in the hair and black amplifier. I kept A. (Comparison 18)

| Take | Frames | Decision |
| --- | --- | --- |
| 1 | 0 to 254 | Open the profile as the head turns. Keep the candle warm and the leaves quiet. |
| 2 | 255 to 507 | Dim the desk and picking hand. Let the face hold the wider shot. |
| 3 | 508 to 760 | Keep the hand slightly pinker than the wood. Soften the highlight on the jeans. |
| 4 | 761 to 1267 | Hold the leg back, reduce red in the wrist shadow and keep a small gold glint on the metal. |
| 5 | 1268 to 1615 | Preserve the rise in light as the face turns toward the camera. Keep the cyan edge behind it. |

I also removed and reduced the local corrections on an earlier pass. The smaller set matched face and hand levels slightly better. The fuller version brought the wood spread from 2.85 to 1.52 and softened the desk and spill. I kept the gradient across the desk and revisited the hands separately. (Comparison 03)

Following the face helped most on the first turn. It made little difference on the last. Delaying both moving corrections by one frame on otherwise identical renders changed levels by at most 0.076 points on the 108 × 192 grid. A small local artifact could still escape that check. (Comparison 19)

## Where the readings misled me

These results use the decoded 4K movies. The [area readings](measurements.csv) use source-defined selections on 108 × 192 frames, every fourth frame starting at each cut, 406 in total. The [moving samples](marks.csv) use 21 × 21 squares placed by eye on the cheek and picking hand in 75 other frames at 540 × 960. For each sample I took the median pixel level per frame, then the median of those levels per take. Values below are spreads across five takes.

| Sample | Previous | First render | V2 | V3 |
| --- | ---: | ---: | ---: | ---: |
| Face region | 2.76 | 2.29 | 1.06 | 1.06 |
| Marked cheek | 5.75 | 4.32 | 3.34 | 3.32 |
| Picking hand region | 4.94 | 7.84 | 1.84 | 2.32 |
| Marked picking hand | 4.86 | 7.80 | 4.07 | 1.93 |
| Guitar wood | 5.22 | 2.45 | 1.31 | 1.34 |
| Shirt | 1.15 | 1.31 | 0.26 | 0.27 |
| Denim | 6.58 | 2.89 | 0.77 | 0.74 |
| Blue wall | 3.43 | 2.59 | 0.22 | 0.20 |
| Foreground | 13.15 | 13.34 | 10.29 | 10.29 |

The foreground includes a different mix of plant and desk in each shot. I kept that variation. [Changing the size of the face rectangle](sampling.csv) on the same 75 frames made V3’s spread jump from 1.83 to 7.22. With the head down the smaller area included ear and neck. (Comparison 10)

I tried to make the cheek levels nearly identical. That brought the spread down to 0.49 in the working renders. It also lit the temple too much at frame 69 and buried part of the cheek in shade at 1132. I kept a wider range. (Comparison 11)

The first render made the hand less consistent than in the previous master. V2 scored well in a fixed area, but the hand leaves that area during a strum at frame 34. Following the hand favored V3. I rejected a closer numerical match that left the thumb too orange and a pinker version that drew attention to the shadow. I kept some warmth in the pickup so it still catches the light. (Comparisons 15 and 16)

These frames informed the final trims, so they cannot independently validate the grade.

## Which technical choices mattered

- Clipping early left a pale stripe beside the head at 337. Compared with gradual compression at output, 19.0% of pixels changed by more than one point in at least one channel across 50 frames. Hard clipping at output changed 0.85%. Keeping color information through the grade mattered most. I did not isolate the effect of Oklab itself. (Comparison 04)
- I compared four table sizes with the direct transform on 655,360 pixels before local adjustments. At 33, 65, 97 and 129 samples per axis, 8.60%, 1.42%, 0.20% and 0.013% of channel readings missed by more than two 10-bit steps. I used 129. The last two looked very similar. (Comparison 07)
- Sharpening and stronger local contrast hardened screws, strings and eye shadows. Moving fingers stayed soft. In a shuffled HD comparison, gentle detail enhancement and the original were close. I kept the original texture. (Comparisons 05 and 12)
- On the same 96 frames, medium CRF 9 scored 50.31 dB luma XPSNR, slow CRF 12 scored 49.63 and medium CRF 11.5 scored 48.92. I chose CRF 9 for fidelity. The shot trims made a much larger visible difference. (Comparison 06)

I shuffled the previous master with 4K proofs of V2 and V3 on 12 frames. The wide angles were close. I preferred the third column at the wrist and pickup, then checked the key. It was V3. I already knew which details distinguished the versions, so this was a preference check.

## Delivery and limits

The playback comparison pairs a local 1080 × 1920 8-bit H.264 transcode with a Mac decode of each master through AVFoundation and ColorSync. The Mac version looks lighter. The foreground stays quieter in both. The HD test uses CRF 22 with a 6 Mb/s cap. Real services, phones and calibrated displays were outside this test. (Comparison 14)

I also tested stronger HD compression on five two-second excerpts. At a 1 Mb/s cap, the eyebrow at 1548 lost fine detail and the grain around the pickup softened. The separation of the hands and wood survived. (Comparison 20)

V3 retains all 1,616 frames at 2160 × 3840 and 24 fps, including the final hold and the short last frame. I verified the movie timestamps, source audio payload, decoded samples and packet timing. Its Rec.709 HEVC picture is 10-bit. The four largest frame-to-frame changes on the survey grid in both files were the four cuts. Frame 650 had the largest average luma error on that grid. At full resolution I measured a mean absolute difference of 1.01 code values out of 1023 on that frame. The soft edge on the moving fingertip was already present going into the encoder. (Comparison 21)

For future films, carry forward the soft contrast, natural skin and clear separation of fingers and wood. Test the palette, curves and windows again on the new sequence. Motion blur in the source still limits detail during the fastest strums.

The local 029 project keeps the competing recipes in `trials/`, grouped by comparison number. The 540-pixel creative tests used 65 samples per axis unless labeled otherwise. The release renderer uses 129 for proofs and exports. The stills from working versions can differ slightly from the decoded movies.

[First render settings](first.json) · [V2](second.json) · [V3](grade.json) · [Area definitions](areas.json) · [Marked points](marks.json)

## Reproduce 029

From the repository root with the original movie and prior master in place, choose an unused output name.

```sh
src=029-video-raw.mov
prior=029-video-color-graded-codex.mov
out=029-reprint.mov

uv run python -m colorist study "$src"
uv run python -m colorist proof "$src" studies/029/grade.json --baseline "$prior"
uv run python -m colorist render "$src" studies/029/grade.json -o "$out"
uv run python -m colorist verify "$src" "$out"
uv run python -m colorist meter "$src" studies/029/areas.json "$prior" "$out" --step 4
uv run python -m colorist meter "$src" studies/029/marks.json "$prior" "$out"
uv run python -m colorist review "$src" "$out" --baseline "$prior"
uv run python -m colorist motion "$src" "$out" --baseline "$prior"
```
