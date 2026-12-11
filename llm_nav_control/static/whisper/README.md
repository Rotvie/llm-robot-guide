# Whisper in the browser

`stream.js`, `libstream.worker.js` and `helpers.js` are the WebAssembly build of the `stream.wasm` example from [whisper.cpp](https://github.com/ggerganov/whisper.cpp) (MIT, Georgi Gerganov). `templates/whisper.html` is adapted from the same example: each transcription is sent to the robot as a command.

The models are not in the repository. Download the ones you want into this folder:

```bash
cd llm_nav_control/static/whisper
wget https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.en-q5_1.bin   # 31 MB
# also available: ggml-base.en-q5_1.bin, ggml-tiny.en.bin, ggml-base.en.bin
```
