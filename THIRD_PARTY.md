# Third-party material

| What | Licence | How it is used |
|---|---|---|
| [Development of an AI Dataset for Object Detection at Construction Sites](https://doi.org/10.17632/rz8723t6d7.2) (Na, Shin, Lee, Yun) | CC BY 4.0 | Training and testing the detector. Two frames, cropped, blurred and annotated, are in `data/frames` and `web/replay/frames`. Only the last part of a three-part archive is published, 23,132 annotated images, and only that part was used. |
| [Seoul TOPIS monthly road speeds](https://topis.seoul.go.kr/refRoom/openRefRoom_1.do), November 2026 | Open data of the City of Seoul. The TOPIS page grants non-commercial use | Mean weekday speed per hour of one link, in `data/sim/road_profile.json` |
| [D-FINE small, COCO weights](https://huggingface.co/ustc-community/dfine-small-coco) | Apache-2.0 | Fine-tuned as the truck detector. The weights are not in this repository |
| [SAM 3](https://huggingface.co/facebook/sam3) (Meta) | SAM License | Truck masks and privacy blur, run beforehand. Gated weights, not redistributed |
| [Claude](https://platform.claude.com) (Anthropic) | Commercial API | Coordinator decisions, the note to the site manager, reading a rejection reason |
| [OR-Tools](https://developers.google.com/optimization) | Apache-2.0 | Scheduler (CP-SAT) |
| FastAPI, Uvicorn, Pydantic, python-dotenv | MIT, BSD-3-Clause, MIT, BSD-3-Clause | Backend |
| [Barlow](https://github.com/jpt/barlow) typeface | SIL OFL 1.1 | Web page, files in `web/fonts` |
| PyTorch, Transformers, OpenCV, pandas, Pillow | BSD-3-Clause, Apache-2.0, Apache-2.0, BSD-3-Clause, MIT-CMU | Vision scripts |

## Reused from the author's earlier work

`vision/sam3.py` takes the SAM 3 wrapper and the blur function from [DumpSpot](https://github.com/hyeongukjeon/dumpspot) (MIT). Everything else was written for this project.
