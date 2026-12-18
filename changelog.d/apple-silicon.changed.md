- On a Mac with Apple silicon, the captions and voice check run Whisper on the Mac's GPU through MLX, the video is
  encoded with VideoToolbox (`video.gpu_encode` turns it on or off), and the voice uses Apple's GPU from 16 GB of
  memory instead of 32, going on with the processor if the GPU runs out of memory.
