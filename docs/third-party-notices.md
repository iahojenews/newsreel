# Third-party notices: optional models and runtimes

Newsreel itself is MIT. The parts below are **not** shipped with it: they are downloaded on the owner's machine
only when the owner installs them, each under its own licence. The list is kept in step with the catalogs
(`newsreel/catalog/*.json`); a test refuses a model whose licence is outside the visual pack's allow-list.

## Visual pack (`newsreel setup-install vision`, newsreel/catalog/vision.json)

| Part | Licence | Source |
|---|---|---|
| YuNet face detector (face_detection_yunet_2023mar.onnx) | MIT | https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet |
| BEN2 Base | MIT | https://github.com/PramaLLC/BEN2 |
| Depth Anything V2 Small (only this size) | Apache-2.0 | https://github.com/DepthAnything/Depth-Anything-V2 |
| PySceneDetect | BSD-3-Clause | https://github.com/Breakthrough/PySceneDetect |
| SAM 2.1 (capable machines only) | Apache-2.0 | https://github.com/facebookresearch/sam2 |
| OpenCV (opencv-python-headless) | Apache-2.0 | https://github.com/opencv/opencv-python |
| ONNX Runtime | MIT | https://github.com/microsoft/onnxruntime |

Not used: Depth Anything V2 Base, Large and Giant (CC-BY-NC-4.0, non-commercial).

## Voice, captions and local language models

VoxCPM2 (voice), Whisper (captions) and the Ollama models of `newsreel/catalog/llm.json` carry the licences their
catalogs and guides name ([local-llm.md](local-llm.md), [../.claude/skills/newsreel/references/voice.md](../.claude/skills/newsreel/references/voice.md)).
