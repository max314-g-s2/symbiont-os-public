T06a companion thread: what was read at the sources for the T06b handoff (D81), 2026-11-30 UTC, 00:01 to 00:21.
Nothing here ran on the box. Every file is a reading; a version or a package named here is a lead and no pin.

hf.py                    the T06 thread's reader of a model repository's tree (docs/runs/2026-11-22_T06/thread/models/hf.py.txt),
                         unchanged: the commit a revision names, and per file its size and, for a file in LFS, the sha256 of
                         its pointer.
trees_2026-11-30.txt     the five repositories at main and at the revisions the T06 thread recorded on 2026-11-21: the
                         recogniser, the vision model's repository, the layout model in its two formats, the formula model.
trees_diff.txt           the two readings compared as sets of lines: no file line differs; four head lines are new because
                         this reading also asked each revision by its hash.
manifests_2026-11-30.txt the route that llama.cpp's own download asks for a tag: which model file and which projector the
                         repository pairs (D123).
heads.py                 range requests of the first 32 MiB of the recogniser, of its projector and of the two projector
                         files of the vision model, read with the installer's own reader (installer/symbiont_install/gguf.py).
heads_2026-11-30.txt     its output: every metadata entry; the tokenizer's arrays by their lengths.
pin_source_2026-11-30.txt  the engine's source at its pin: the lines that name the recogniser's architecture and the two
                         projector types. Read, not run.
d45_search_2026-11-30.txt  the search for a conversion of the recogniser by ggml-org (D45): none.
pypi.py, pypi_2026-11-30.txt  the package index's record of paddleocr, paddlex and paddlepaddle.

Read and not copied into the repository (third parties' texts; each is named by its place and by the name git gives its bytes):
  PaddlePaddle/PaddleOCR-VL-1.6-GGUF at 511b09642bb324401f15f97cc23bc67e8f0a291d: README.md, 14958 bytes, git blob
    cc04233e55388315f706b87f4614b2299f689b3d (the server's command line with --mmproj and --temp 0; paddlepaddle 3.2.1 or
    above and paddleocr[doc-parser] 3.6.0 or above; pipeline_version v1.6, vl_rec_backend llama-cpp-server; six prompts by
    kind of region); chat_template.jinja, 1831 bytes, git blob 2755cf9e4ff507cd56889585720934092b058513.
  PaddlePaddle/PP-DocLayoutV3 at 241f8bdfc77a7c7bee915a5057aaee58c235a8d3: README.md, 12092 bytes, git blob
    3b22ab9b69ed88281455807cc3d7917f7748827b (line 46: these are the weights for the PaddlePaddle framework, the other
    repository holds the safetensors); inference.yml, 1482 bytes, git blob ed7472400b398e0e0e032893f7986b32692980e7 (model
    name PP-DocLayoutV3, architecture DETR, input 800 by 800).
  ggml-org/gemma-4-26B-A4B-it-GGUF at 1ca99aae748b4b01f609fa51eb23682ee5f00b85: README.md, 717 bytes, git blob
    24df3c8d71110b453a23b9dc5197c54ee8c34557.
  docling-project/CodeFormulaV2 at ecedbe111d15c2dc60bfd4a823cbe80127b58af4: README.md, 1511 bytes, git blob
    70e88257bb1fb46b470fd1efbb163a9ac967c575 (licence cdla-permissive-2.0).
  PaddlePaddle/PaddleOCR on GitHub at the tag v3.7.0: docs/version3.x/pipeline_usage/PaddleOCR-VL.en.md, 158914 bytes,
    git blob 719c3a4ecd6f56cbf53236ad23c9d0d1428e454e (lines 30, 255 to 257 and 262 to 268: an x64 CPU takes the manual
    installation, the published image is for NVIDIA; lines 327 to 345: the install lines; lines 427 to 529: the parameters
    of the layout model and of the recogniser's service; lines 613 to 628: merge_layout_blocks and the ignored labels;
    lines 1842 to 1854: the llama.cpp server; lines 1904 to 1912 and 1981 to 1988: the client's settings and its requests
    at once; line 2010: one request at a time; lines 2141 to 2212: the manual deployment with paddlex --serve; lines 3330
    to 3340: the cap on a PDF's pages), and docs/version3.x/pipeline_usage/PaddleOCR-VL-Intel-Arc-GPU.en.md, 15162
    bytes, git blob ca2cccd67eff92ac92a8a73efd0858d1feed4491 (line 12: verified on one discrete card; lines 54 to 59 and
    123 to 127: images of about 31 and 30 GB with vLLM; line 104: the service is not called directly).
  llama.cpp at b1b770d90d94cad9e9ea5b993bdbc383a522fb28: common/arg.cpp, 226516 bytes, git blob
    6bf9355fb0ff12f2dd8484846c5cfa04e108bf0e (lines 2541 to 2608: the projector's options).
  spdx/license-list-data on GitHub at the tag v3.25.0: text/CDLA-Permissive-2.0.txt, 2354 bytes, 35 lines, git blob
    cc0f954b59ba22a5c892e9833b0013aa281f5838, read on 2026-11-30T00:35:06Z for Max's question on the formula model's
    licence (D128): section 1.1, use, modify and share; section 2.1, sharing on the one condition that the agreement's
    text is made available with what is shared; no clause names a purpose. The word "purpose" stands once, in the
    warranty's line 23; the word "commercial" stands nowhere.
Not read: the page of the pipeline's documentation on the web (its address stood only in a fetched file, and the fetch asked
for an approval that nobody gave); the same text was read in the repository at the tag instead.
