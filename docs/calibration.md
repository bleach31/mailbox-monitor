# Offline reference calibration (experimental)

Default is disabled and every frame is UNKNOWN. No automatic learning from an unverified image.

After the camera is mounted, export an authenticated, verified EMPTY frame into a private local directory as empty.jpg. Set calibration.json explicitly with empty_max, occupied_min, addition_min, min_luminance, min_contrast, pixel_delta. The synthetic test values (.015,.04,.03,15,15,45) are **not recommended real-world thresholds**. Label empty, postcard, overlapping mail, additional mail, removed mail, lighting changes, camera shift and darkness images; measure false negatives/positives and tune on a training subset, then verify on a separate labelled set. Do not enable in production until that evidence is accepted. Set CALIBRATION_DIR to a read-only mounted private directory, restart. Invalid configuration fails startup. Remove CALIBRATION_DIR to return to UNKNOWN. Never commit reference or real mail images.

The initial algorithm compares normalized grayscale frames with the empty reference and uses a dead band, minimum brightness/contrast and exact geometry checks. New changed area with minimal removal is a **possible** addition, not proven identity. Shadows, repositioning, overlap, camera motion and exposure changes can invalidate results. No OCR, count or semantic classification claimed. Detector and state transaction are serialized, retries do not invoke detector again. Existing capture history is not reclassified on configuration change; recalibrate with a fresh staging database if the camera moves.

## Offline acceptance report

From server/, run `python -m mailbox_monitor.evaluate /private/calibration /private/dataset /private/labels.csv`. CSV header is sequence,image,occupancy,addition. Use chronological rows grouped by sequence, paths relative to dataset, occupancy EMPTY/OCCUPIED/UNKNOWN, addition 0/1. A new sequence resets previous known image. The report contains aggregate confusion counts and addition predictions, not image names. Evaluate a held-out dataset after tuning; report OCCUPIED->EMPTY as false negatives and UNKNOWN separately. No automatic production enablement or automatic threshold tuning.
