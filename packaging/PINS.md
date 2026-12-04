# Pinned upstream files for the v0.2.25 Windows offline package

Every archive below is downloaded by `packaging/build_offline_release.py` and refused when the SHA-256 differs. The hashes are the ones published with [Niko1221/Strata v0.2.25](https://github.com/Niko1221/Strata/releases/tag/v0.2.25), the Hy4 engine on [v0.2.21](https://github.com/Niko1221/Strata/releases/tag/v0.2.21), the Qwen DFlash drafters on [v0.2.16](https://github.com/Niko1221/Strata/releases/tag/v0.2.16), and the Node 24.12.0 pin named by that tag's `app/desktop/scripts/fetch-node.sh`.

This repository packages Windows only. The app and the Terminal are 0.2.25 (commit `781d7d55abe30e99eb9394a8601f68536cf99f6c`). Control and the Qwen, Inkling and Ling engines are 0.1.73. The Hy4 engine is 0.1.67 and is unchanged from the 0.2.21 release.

| File | SHA-256 |
| --- | --- |
| `node-v24.12.0-win-x64.zip` | `9c125f61ae947b52e779095830f9cac267846a043ef7192183c84016aaad2812` |
| `strata-control-0.1.73-windows-x86_64.zip` | `53f5d172b202265d6127663e75084bf1345ef8edebc89fd02cb2e73c1d0303aa` |
| `strata-engine-0.1.73-windows-x86_64-cuda-cuda12.tar.gz` | `0283ac99a37ba8e8bae245d0a7a2934aac5358c604b42ef97fa8825261280944` |
| `strata-engine-0.1.73-windows-x86_64-cuda-cuda13.tar.gz` | `565f9ef08481ea807edc19f9ea6f9b30356758089c0eb2bf6265e84c3379b186` |
| `strata-inkling-0.1.73-windows-x86_64-cuda-cuda12.tar.gz` | `239e74bf821e579799da8c64b2677fec7a8b88d6e2c41873e0e6de6ccfab59c7` |
| `strata-inkling-0.1.73-windows-x86_64-cuda-cuda13.tar.gz` | `e60431ab33d5bdb13f2380392cd8412097e3ba80a3aca1aaae61acb1e4db9b8e` |
| `strata-ling32-0.1.73-windows-x86_64-cuda-cuda12.tar.gz` | `d4da71d1fa13745b2d37b289d422610ab454294c058ba81024032885f9602588` |
| `strata-ling32-0.1.73-windows-x86_64-cuda-cuda13.tar.gz` | `4f69e6be41e4fde8099e11c6b949f4dec406b1d995e30419e503b1c8fb8c2111` |
| `strata-hy4-0.1.67-windows-x86_64-cuda-cuda12.tar.gz` | `27ce2ff9d01397237078de40a1c88003eef242f4afceab5b74c0e99fd70fed65` |
| `strata-hy4-0.1.67-windows-x86_64-cuda-cuda13.tar.gz` | `716de060a5ea64892375de0d40854f430b1aa013f9d305c98077be55779ff511` |
| `qwen3.8-flash-next-dflash2.strata1.q4_0-selq4.pack` | `4df2e5ab2b47c064afbe662e16e4f06569877125c2d0e2123a4ac755266c664c` |
| `qwen3.8-flash-next-dflash2.strata1.q4_0-bf16sel.pack` | `34ca17fee701ff088b6069acc35a26661d237953f5d114be0a3f7dae3ec5cda9` |

`setup.py` still names llama.cpp commit `3cf03257f219afbe7334045ff7c6a06ac68c627d`, and `get_llama_cpp()` no longer downloads that tree. The Control package vendors `third_party/strata-gguf-py` from that pin, so this package does not download the llama.cpp zip.

The stock DFlash2 pack is not a release file. It is the same bytes the 0.2.13 offline package shipped, built from `incoai/Qwen3.8-Flash-Next-DFlash2` revision `a22a1744e85c17364dcc54a6a420af7135d4c7f6`. `qwen3.8-flash-next-dflash2.q4_0.pack` is SHA-256 `cda40d62d0eb8f37ed6e272142641a1d2f0de4a32f9e14d0416e7a71534849f1`. The selector conversion is SHA-256 `4a42b98220ea7880664002c8edda1563aecbae754b762a2e2f31b2b91ee93ecd`. A file that does not match is not shipped.

MTP tensors are the Qwen3.8-Flash-Next revision `de4b8e4d43b917e7706784d8bb445c9af86a3540`, packed with `tools/mtp_pack.py --experts q2_0` and `tools/mtp_rt.py`. The Q2_0 runtime layout in 0.2.25 is the same blob the 0.2.13 package shipped (`mtp_rt.py` still writes that layout and does not add `experts.txt` for Q2_0). The runtime that is shipped is `data/mtp/rt/`:

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `experts.bin` | 707788800 | `09398406be61f1f54c93861f449e48b8df0bfccbc9ec9b2b7636775a6ea9244f` |
| `dense.bin` | 116099072 | `c724dc0b0822ada5d2977bf5bde821605feabaa64ea2e0045b67ca656329070a` |
| `dense.txt` | 1851 | `991456cf4eb266eb8a888c349e548d11bc640f5dbd9149439aa9786af0f732fd` |
