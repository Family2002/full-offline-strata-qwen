#!/usr/bin/env python3
"""Build the offline Windows installer.

The script clones the pinned upstream tag, applies patches/offline-entry-v0.2.25.patch,
downloads the pinned upstream binaries, and packs a Windows installer plus a drafts
archive. It does not commit those binaries. A machine that already has the patched
tree and the download cache can reuse them:

    STRATA_SRC=/tmp/strata-v0225 STRATA_CACHE=/tmp/strata-offline-cache-0225 \\
        python3 packaging/build_offline_release.py

    python3 packaging/build_offline_release.py --dry-run

The Windows PC does not run this script. Nothing here installs a GPU driver.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import textwrap
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCH_OFFLINE = ROOT / "patches" / "offline-entry-v0.2.25.patch"
CACHE = Path(os.environ.get("STRATA_CACHE", "/tmp/strata-offline-cache-0225"))
WORK = Path(os.environ.get("STRATA_WORK", "/tmp/strata-offline-work-0225"))
OUT = Path(os.environ.get("STRATA_OUT", "/tmp/strata-offline-out-0225"))
UPSTREAM = "https://github.com/Niko1221/Strata.git"
TAG = "v0.2.25"
TAG_COMMIT = "781d7d55abe30e99eb9394a8601f68536cf99f6c"
RELEASE = "https://github.com/Niko1221/Strata/releases/download/v0.2.25/"
RELEASE_0216 = "https://github.com/Niko1221/Strata/releases/download/v0.2.16/"
RELEASE_0221 = "https://github.com/Niko1221/Strata/releases/download/v0.2.21/"
PART = 1900 * 1024 * 1024  # under GitHub's 2 GiB asset limit

PINS = {
    "node-win.zip": (
        "https://nodejs.org/dist/v24.12.0/node-v24.12.0-win-x64.zip",
        "9c125f61ae947b52e779095830f9cac267846a043ef7192183c84016aaad2812",
    ),
    "control-win.zip": (
        RELEASE + "strata-control-0.1.73-windows-x86_64.zip",
        "53f5d172b202265d6127663e75084bf1345ef8edebc89fd02cb2e73c1d0303aa",
    ),
    "engine-win-cuda12.tar.gz": (
        RELEASE + "strata-engine-0.1.73-windows-x86_64-cuda-cuda12.tar.gz",
        "0283ac99a37ba8e8bae245d0a7a2934aac5358c604b42ef97fa8825261280944",
    ),
    "engine-win-cuda13.tar.gz": (
        RELEASE + "strata-engine-0.1.73-windows-x86_64-cuda-cuda13.tar.gz",
        "565f9ef08481ea807edc19f9ea6f9b30356758089c0eb2bf6265e84c3379b186",
    ),
    "inkling-win-cuda12.tar.gz": (
        RELEASE + "strata-inkling-0.1.73-windows-x86_64-cuda-cuda12.tar.gz",
        "239e74bf821e579799da8c64b2677fec7a8b88d6e2c41873e0e6de6ccfab59c7",
    ),
    "inkling-win-cuda13.tar.gz": (
        RELEASE + "strata-inkling-0.1.73-windows-x86_64-cuda-cuda13.tar.gz",
        "e60431ab33d5bdb13f2380392cd8412097e3ba80a3aca1aaae61acb1e4db9b8e",
    ),
    "ling-win-cuda12.tar.gz": (
        RELEASE + "strata-ling32-0.1.73-windows-x86_64-cuda-cuda12.tar.gz",
        "d4da71d1fa13745b2d37b289d422610ab454294c058ba81024032885f9602588",
    ),
    "ling-win-cuda13.tar.gz": (
        RELEASE + "strata-ling32-0.1.73-windows-x86_64-cuda-cuda13.tar.gz",
        "4f69e6be41e4fde8099e11c6b949f4dec406b1d995e30419e503b1c8fb8c2111",
    ),
    "hy4-win-cuda12.tar.gz": (
        RELEASE_0221 + "strata-hy4-0.1.67-windows-x86_64-cuda-cuda12.tar.gz",
        "27ce2ff9d01397237078de40a1c88003eef242f4afceab5b74c0e99fd70fed65",
    ),
    "hy4-win-cuda13.tar.gz": (
        RELEASE_0221 + "strata-hy4-0.1.67-windows-x86_64-cuda-cuda13.tar.gz",
        "716de060a5ea64892375de0d40854f430b1aa013f9d305c98077be55779ff511",
    ),
    "dflash-selq4.pack": (
        RELEASE_0216 + "qwen3.8-flash-next-dflash2.strata1.q4_0-selq4.pack",
        "4df2e5ab2b47c064afbe662e16e4f06569877125c2d0e2123a4ac755266c664c",
    ),
    "dflash-bf16sel.pack": (
        RELEASE_0216 + "qwen3.8-flash-next-dflash2.strata1.q4_0-bf16sel.pack",
        "34ca17fee701ff088b6069acc35a26661d237953f5d114be0a3f7dae3ec5cda9",
    ),
}

WIN_ENGINES = {
    "engine-win-cuda12.tar.gz": "0.1.73-windows-x86_64-cuda-cuda12",
    "engine-win-cuda13.tar.gz": "0.1.73-windows-x86_64-cuda-cuda13",
}

# Shape engines live at components/shapes/<shape>/engine/<folder>, not beside the Qwen engine.
SHAPE_ENGINES = {
    "inkling2": {
        "inkling-win-cuda12.tar.gz": "0.1.73-windows-x86_64-cuda-cuda12",
        "inkling-win-cuda13.tar.gz": "0.1.73-windows-x86_64-cuda-cuda13",
    },
    "ling32": {
        "ling-win-cuda12.tar.gz": "0.1.73-windows-x86_64-cuda-cuda12",
        "ling-win-cuda13.tar.gz": "0.1.73-windows-x86_64-cuda-cuda13",
    },
    "hy4": {
        "hy4-win-cuda12.tar.gz": "0.1.67-windows-x86_64-cuda-cuda12",
        "hy4-win-cuda13.tar.gz": "0.1.67-windows-x86_64-cuda-cuda13",
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(name: str) -> Path:
    url, want = PINS[name]
    CACHE.mkdir(parents=True, exist_ok=True)
    dest = CACHE / name
    if dest.is_file() and sha256(dest) == want:
        print(f"cached {name}", flush=True)
        return dest
    print(f"downloading {url}", flush=True)
    part = dest.with_suffix(dest.suffix + ".part")
    subprocess.run(["curl", "-fL", "--retry", "5", "--retry-all-errors", "-o", str(part), url], check=True)
    got = sha256(part)
    if got != want:
        part.unlink(missing_ok=True)
        raise SystemExit(f"{name} hash {got} != {want}")
    part.replace(dest)
    return dest


def copy_tree(src: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.map"))


def prepare_source(env_name: str, dest: Path) -> Path:
    given = os.environ.get(env_name)
    if given:
        path = Path(given)
        if not (path / "terminal" / "strata_control" / "windows_offline.py").is_file():
            raise SystemExit(f"{env_name}={path} has no offline entry")
        print(f"reuse {env_name} {path}", flush=True)
        return path
    if dest.exists() and (dest / "terminal" / "strata_control" / "windows_offline.py").is_file():
        return dest
    if dest.exists():
        shutil.rmtree(dest)
    print(f"cloning {TAG} into {dest}", flush=True)
    subprocess.run(["git", "clone", "--depth", "1", "--branch", TAG, UPSTREAM, str(dest)], check=True)
    subprocess.run(["git", "apply", "--whitespace=nowarn", str(PATCH_OFFLINE)], cwd=dest, check=True)
    return dest


def ensure_host_dist(src: Path) -> None:
    dist = src / "app" / "host" / "dist" / "index.html"
    if dist.is_file():
        return
    host = src / "app" / "host"
    subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=host, check=True)
    subprocess.run(["npx", "vite", "build"], cwd=host, check=True)
    if not dist.is_file():
        raise SystemExit("host build did not write dist/index.html")


def extract_engines(payload: Path, mapping: dict[str, str], dest_root: Path | None = None) -> None:
    base = dest_root if dest_root is not None else payload / "components" / "engine"
    for archive_name, folder_name in mapping.items():
        dest = base / folder_name
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        with tarfile.open(fetch(archive_name)) as archive:
            archive.extractall(dest)
        if not (dest / "engine-component.json").is_file():
            raise SystemExit(f"{archive_name} has no engine-component.json")


def overlay_control(payload: Path, src: Path) -> None:
    term = src / "terminal"
    control = payload / "control"
    for name in ("strata.py", "setup.py"):
        shutil.copy2(term / name, control / name)
    for name in ("strata_cli", "strata_control", "serve"):
        copy_tree(term / name, control / name)
    tools = control / "tools"
    tools.mkdir(exist_ok=True)
    shutil.copy2(term / "tools" / "mtp_fetch.py", tools / "mtp_fetch.py")
    packaged = control / "packaging"
    packaged.mkdir(exist_ok=True)
    shutil.copy2(src / "tools" / "packaging" / "binary_deps.py", packaged / "binary_deps.py")
    if not (packaged / "binary_deps.py").is_file():
        raise SystemExit("control/packaging/binary_deps.py was not staged")


def stage_host(payload: Path, src: Path) -> None:
    host = payload / "host"
    copy_tree(src / "app" / "host" / "server", host / "server")
    copy_tree(src / "app" / "host" / "dist", host / "dist")
    if not (host / "dist" / "index.html").is_file():
        raise SystemExit("host/dist/index.html is missing")


def copy_drafts(data: Path, src: Path, mtp_rt: Path | None) -> None:
    """DFlash2 tuned packs, draft vocabularies, and the prepared MTP runtime when it exists."""
    folder = data / "dflash2"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fetch("dflash-selq4.pack"), folder / "qwen3.8-flash-next-dflash2.strata1.q4_0-selq4.pack")
    shutil.copy2(fetch("dflash-bf16sel.pack"), folder / "qwen3.8-flash-next-dflash2.strata1.q4_0-bf16sel.pack")
    notice = src / "terminal" / "data" / "dflash2-tuned"
    if (notice / "LICENSE").is_file():
        shutil.copy2(notice / "LICENSE", folder / "LICENSE-dflash2-tuned")
    if (notice / "NOTICE.md").is_file():
        shutil.copy2(notice / "NOTICE.md", folder / "NOTICE-dflash2-tuned.md")
    vocab_dir = src / "terminal" / "data"
    vocab_names = tuple(sorted(path.name for path in vocab_dir.glob("draft_vocab*.bin")))
    for name in vocab_names:
        src_file = vocab_dir / name
        if src_file.is_file():
            shutil.copy2(src_file, folder / name)
    extra = Path(os.environ.get("STRATA_DFLASH_EXTRA", "/tmp/dflash-extra"))
    # The stock pack is what sets without a tuned entry use. It is built on this machine from the
    # pinned safetensors file and kept only when it matches the hash in strata_control/drafting.py.
    known = {
        "qwen3.8-flash-next-dflash2.q4_0.pack": "cda40d62d0eb8f37ed6e272142641a1d2f0de4a32f9e14d0416e7a71534849f1",
        "qwen3.8-flash-next-dflash2.q4_0-selq4.pack": "4a42b98220ea7880664002c8edda1563aecbae754b762a2e2f31b2b91ee93ecd",
    }
    if not extra.is_dir():
        raise SystemExit(f"stock DFlash packs were not at {extra}")
    for name, want in known.items():
        path = extra / name
        if not path.is_file() or sha256(path) != want:
            got = sha256(path) if path.is_file() else "missing"
            raise SystemExit(f"{name} hash {got} != {want}")
        shutil.copy2(path, folder / name)
        print(f"included {name}", flush=True)
    mtp_pins = {
        "experts.bin": "09398406be61f1f54c93861f449e48b8df0bfccbc9ec9b2b7636775a6ea9244f",
        "dense.bin": "c724dc0b0822ada5d2977bf5bde821605feabaa64ea2e0045b67ca656329070a",
        "dense.txt": "991456cf4eb266eb8a888c349e548d11bc640f5dbd9149439aa9786af0f732fd",
    }
    if mtp_rt is None or not (mtp_rt / "experts.bin").is_file():
        raise SystemExit("the prepared MTP runtime (experts.bin) is required")
    for name, want in mtp_pins.items():
        path = mtp_rt / name
        got = sha256(path) if path.is_file() else "missing"
        if got != want:
            raise SystemExit(f"mtp {name} hash {got} != {want}")
    rt = data / "mtp" / "rt"
    if rt.exists():
        shutil.rmtree(rt)
    shutil.copytree(mtp_rt, rt)
    for name in vocab_names:
        src_file = vocab_dir / name
        if src_file.is_file() and not (rt / name).is_file():
            shutil.copy2(src_file, rt / name)


def write_common_notes(payload: Path, text: str, build: str) -> None:
    (payload / "使用说明.txt").write_text(text, encoding="utf-8")
    (payload / "OFFLINE_BUILD.txt").write_text(build, encoding="utf-8")


def windows_note() -> str:
    return textwrap.dedent("""
        Strata 0.2.25 离线安装包（Windows 10/11 x64，NVIDIA CUDA 12 与 CUDA 13）

        应用页面来自上游 Niko1221/Strata 标签 v0.2.25（提交 781d7d55a）。
        打进包里的 Windows Control 是发布文件 strata-control-0.1.73-windows-x86_64.zip：
        VERSION 文件是 0.1.73，Terminal 的产品版本字符串是 0.2.25，提交 781d7d55a。

        每一种模型引擎都有 CUDA 12 和 CUDA 13 两套，目录分开，不会把两套 DLL 放进同一个搜索路径。
        读到显卡代码并且两套都符合时用 CUDA 13。达不到 CUDA 13 时用 CUDA 12。
        没有读到计算能力时不猜 CUDA 13，改用仍包含较旧显卡代码的 CUDA 12。
        手动指定：Start-Strata.cmd --cuda 13 或 --cuda 12。不符合清单就退出。
        同一次选择会写到 Qwen、Inkling、Ling、Hy4 各自的目录上。
        电脑里装了 CUDA Toolkit 不会被当成驱动已经达标，它的目录也不会留在 PATH 里。

        Qwen（strata-engine 0.1.73），components\\engine\\
        - CUDA 12：0.1.73-windows-x86_64-cuda-cuda12
          显卡代码 sm_60、sm_61、sm_70、sm_75、sm_80、sm_86、sm_89、sm_120（另有 compute_89 的 PTX）
          驱动门槛 NVIDIA 576.02
        - CUDA 13：0.1.73-windows-x86_64-cuda-cuda13
          显卡代码 sm_75、sm_86、sm_89、sm_120（另有 compute_120 的 PTX）
          驱动门槛 NVIDIA 580.65

        Inkling（strata-inkling 0.1.73），components\\shapes\\inkling2\\engine\\
        - CUDA 12 驱动门槛 NVIDIA 576.02，含 sm_60 到 sm_120 和 compute_120
        - CUDA 13 驱动门槛 NVIDIA 580.65，含 sm_75、sm_80、sm_86、sm_89、sm_120 和 compute_120

        Ling（strata-ling32 0.1.73），components\\shapes\\ling32\\engine\\
        - CUDA 12 驱动门槛 NVIDIA 575.51，含 sm_61、sm_70、sm_75、sm_80、sm_86、sm_89、sm_120 和 compute_120
        - CUDA 13 驱动门槛 NVIDIA 580.65，含 sm_75、sm_80、sm_86、sm_89、sm_120 和 compute_120

        Hy4（strata-hy4 0.1.67，仍是 v0.2.21 发布里的那一份，本版没有新的 Hy4 引擎），
        components\\shapes\\hy4\\engine\\
        - CUDA 12 驱动门槛 NVIDIA 576.02，含 sm_70、sm_75、sm_80、sm_86、sm_89、sm_120 和 compute_120
        - CUDA 13 驱动门槛 NVIDIA 580.65，含 sm_75、sm_80、sm_86、sm_89、sm_120 和 compute_120

        这是 0.2.25 的 offline-r1。control\\packaging\\binary_deps.py 和启动程序放在一起。

        没有网也能安装和第一次打开。不安装 WebView2、Python、Node、VC++ 或 CUDA Toolkit。
        用这台电脑上已经有的浏览器打开窗口里打印的 http://127.0.0.1:8791/ 。
        模型权重不在这个包里。页面里选择已经下好的模型，或 Start-Strata.cmd --model 指向那个文件或文件夹。
        本包装进 Qwen、Inkling、Ling 和 Hy4 的 CUDA 引擎。DeepSeek 引擎不在这个包里。

        草稿：Qwen 的 DFlash2（含 0.2.16 发布里的调优包，以及库存 Q4_0 包和它的 selector 转换）
        和准备好的 MTP 运行时在单独的 drafts 压缩包里。
        解压到本目录的 data\\ 下（与 Start-Strata.cmd 同级出现 data\\dflash2 和 data\\mtp）。
        若那些文件不在，启动不会下载它们：DFlash2 保持未安装，选择 MTP 时准备步骤会停下并说明缺文件。

        页面里的 Drafting 可以选择 Auto、MTP、DFlash2 或 Off。
        选中之后，页面上的草稿说明会显示当前用的是哪一种。

        显卡驱动是唯一需要目标系统自己具备的 GPU 组件。没有 NVIDIA 驱动时，程序只报告缺驱动并退出。
    """).strip() + "\n"


def start_cmd() -> str:
    return textwrap.dedent(r"""
        @echo off
        setlocal
        cd /d "%~dp0"
        if not exist "%~dp0data\dflash2\qwen3.8-flash-next-dflash2.strata1.q4_0-selq4.pack" (
          echo DFlash2 pack is not in data\dflash2. Extract the drafts archive here before the first start if you need drafting offline.
          echo Drafting stays off until those files are present. Nothing will be downloaded.
        )
        "%~dp0control\python\python.exe" "%~dp0control\strata.py" offline --root "%~dp0." %*
        if errorlevel 1 (
          echo.
          echo Strata did not start. The message above names what is missing.
          pause
        )
    """).lstrip().replace("\n", "\r\n")


def build_record() -> str:
    lines = [
        "offline-v0.2.25-r1 windows",
        f"upstream tag {TAG} commit {TAG_COMMIT}",
        "app host built from that tag plus the offline entry",
        "node 24.12.0",
        "llama.cpp commit 3cf03257 is vendored as third_party/strata-gguf-py inside the control package; the zip is not downloaded",
        "serve/server.py is the patched checkout, not the untouched copy from the control archive",
        "control/packaging/binary_deps.py is installed",
        "model weights are not included",
        "control strata-control-0.1.73-windows-x86_64.zip VERSION 0.1.73 PRODUCT_VERSION 0.2.25",
        f"control commit recorded in that zip: {TAG_COMMIT}",
        "qwen engine cuda12 0.1.73 sha256 0283ac99a37ba8e8bae245d0a7a2934aac5358c604b42ef97fa8825261280944 driver 576.02",
        "qwen engine cuda13 0.1.73 sha256 565f9ef08481ea807edc19f9ea6f9b30356758089c0eb2bf6265e84c3379b186 driver 580.65",
        "inkling cuda12 0.1.73 sha256 239e74bf821e579799da8c64b2677fec7a8b88d6e2c41873e0e6de6ccfab59c7 driver 576.02",
        "inkling cuda13 0.1.73 sha256 e60431ab33d5bdb13f2380392cd8412097e3ba80a3aca1aaae61acb1e4db9b8e driver 580.65",
        "ling cuda12 0.1.73 sha256 d4da71d1fa13745b2d37b289d422610ab454294c058ba81024032885f9602588 driver 575.51",
        "ling cuda13 0.1.73 sha256 4f69e6be41e4fde8099e11c6b949f4dec406b1d995e30419e503b1c8fb8c2111 driver 580.65",
        "hy4 cuda12 0.1.67 from v0.2.21 sha256 27ce2ff9d01397237078de40a1c88003eef242f4afceab5b74c0e99fd70fed65 driver 576.02",
        "hy4 cuda13 0.1.67 from v0.2.21 sha256 716de060a5ea64892375de0d40854f430b1aa013f9d305c98077be55779ff511 driver 580.65",
        "Qwen DFlash tuned packs are the v0.2.16 release files",
        "DFlash2 stock packs and the Q2_0 MTP runtime are the separate drafts archive, extracted into data\\",
    ]
    return "\n".join(lines) + "\n"


def preflight(payload: Path, src: Path) -> None:
    for name in list(sys.modules):
        if name == "binary_deps" or name == "node_runtime" or name == "strata_control" or name.startswith("strata_control."):
            del sys.modules[name]
    sys.path.insert(0, str(src / "terminal"))
    sys.path.insert(0, str(src / "tools" / "packaging"))
    from strata_control.windows_offline import preflight as check
    report = check(payload)
    if not report.ok:
        for issue in report.issues:
            print(issue.line(), file=sys.stderr)
        raise SystemExit(f"preflight failed for {payload}")
    import binary_deps
    folders = list((payload / "components" / "engine").iterdir())
    shapes = payload / "components" / "shapes"
    if shapes.is_dir():
        folders.extend(path for path in shapes.glob("*/*/*") if (path / "engine-component.json").is_file())
    for folder in folders:
        if not folder.is_dir():
            continue
        bad = binary_deps.uncovered(folder)
        if bad:
            raise SystemExit(f"{folder.name} import closure is open: {bad[:8]}")
    node_bad = binary_deps.uncovered(payload / "node")
    if node_bad:
        raise SystemExit(f"node import closure is open: {node_bad[:8]}")


def product_version(control: Path) -> str:
    text = (control / "strata_cli" / "__init__.py").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("PRODUCT_VERSION"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("PRODUCT_VERSION missing")


def nsis(payload: Path, outfile: Path) -> None:
    nsi = WORK / "offline.nsi"
    nsi.write_text(textwrap.dedent(f"""
        Unicode true
        SetCompressor zlib
        RequestExecutionLevel user
        Name "Strata 0.2.25 Offline"
        OutFile "{outfile.as_posix()}"
        InstallDir "$LOCALAPPDATA\\StrataOffline"
        ShowInstDetails show
        Section
          SetOutPath "$INSTDIR"
          File /r "{payload.as_posix()}/*"
          CreateShortcut "$DESKTOP\\Strata Offline.lnk" "$INSTDIR\\Start-Strata.cmd"
        SectionEnd
    """).lstrip(), encoding="utf-8")
    subprocess.run(["makensis", "-NOCD", str(nsi)], check=True)


def split_file(path: Path, dest_dir: Path) -> list[Path]:
    if path.stat().st_size <= PART:
        target = dest_dir / path.name
        if path.resolve() != target.resolve():
            shutil.copy2(path, target)
        return [target]
    prefix = dest_dir / (path.name + ".part-")
    subprocess.run(["split", "-b", str(PART), "-d", "-a", "2", str(path), str(prefix)], check=True)
    parts = sorted(dest_dir.glob(path.name + ".part-*"))
    total = sum(item.stat().st_size for item in parts)
    if total != path.stat().st_size:
        raise SystemExit(f"parts of {path.name} sum {total} != {path.stat().st_size}")
    return parts


def checksum_lines(paths: list[Path]) -> str:
    lines = []
    for path in paths:
        lines.append(f"{sha256(path)}  {path.name}  {path.stat().st_size}")
    return "\n".join(lines) + "\n"


def dry_run() -> int:
    if not PATCH_OFFLINE.is_file():
        raise SystemExit(f"missing {PATCH_OFFLINE}")
    if any("linux" in name for name in PINS):
        raise SystemExit("a pin name still contains linux")
    note = windows_note()
    cmd = start_cmd()
    record = build_record()
    if "python.exe" not in cmd or "offline" not in cmd:
        raise SystemExit("Windows start script is incomplete")
    if "binary_deps.py" not in note or "drafts" not in note:
        raise SystemExit("Windows note is incomplete")
    if "0.1.59" in record:
        raise SystemExit("build record still names the 0.2.13 control package")
    print("dry-run: Windows installer and drafts archive only")
    print(f"patch {PATCH_OFFLINE.name} ({PATCH_OFFLINE.stat().st_size} bytes)")
    print("pins " + ", ".join(PINS))
    print("engines " + ", ".join(WIN_ENGINES.values()))
    print("shapes " + ", ".join(f"{shape}:{','.join(folders.values())}" for shape, folders in SHAPE_ENGINES.items()))
    print("outputs: windows setup exe, drafts.tar (split when over 1900 MiB)")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--dry-run"]:
        return dry_run()
    if args:
        raise SystemExit(f"unknown arguments: {args}")
    if not PATCH_OFFLINE.is_file():
        raise SystemExit("patches are missing")
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    windows_src = prepare_source("STRATA_SRC", WORK / "src-windows")
    ensure_host_dist(windows_src)
    mtp_rt = Path(os.environ.get("STRATA_MTP_RT", "/tmp/mtp-rt"))
    if not (mtp_rt / "experts.bin").is_file():
        print(f"MTP runtime not at {mtp_rt}; drafts will record it as missing", flush=True)
        mtp_rt = None

    # Drafters stay out of the NSIS installer so the exe stays under 2 GiB.
    win = WORK / "windows-payload"
    if win.exists():
        shutil.rmtree(win)
    win.mkdir(parents=True)
    sys.path.insert(0, str(windows_src / "tools" / "packaging"))
    import node_runtime
    node_runtime.extract(fetch("node-win.zip"), win / "node")
    with zipfile.ZipFile(fetch("control-win.zip")) as archive:
        archive.extractall(win / "control")
    overlay_control(win, windows_src)
    extract_engines(win, WIN_ENGINES)
    for shape, mapping in SHAPE_ENGINES.items():
        extract_engines(win, mapping, win / "components" / "shapes" / shape / "engine")
    stage_host(win, windows_src)
    (win / "Start-Strata.cmd").write_bytes(start_cmd().encode("utf-8"))
    if product_version(win / "control") != "0.2.25":
        raise SystemExit("windows PRODUCT_VERSION is not 0.2.25")
    version_text = (win / "control" / "VERSION").read_text(encoding="utf-8").strip()
    if version_text != "0.1.73":
        raise SystemExit(f"windows VERSION file is {version_text}, expected 0.1.73")
    write_common_notes(win, windows_note(), build_record())
    preflight(win, windows_src)
    exe = WORK / "Strata-0.2.25-offline-r1-windows-x64-cuda12-cuda13-setup.exe"
    if exe.exists():
        exe.unlink()
    print("makensis", flush=True)
    nsis(win, exe)

    drafts = WORK / "drafts-root" / "data"
    if drafts.exists():
        shutil.rmtree(drafts.parent)
    copy_drafts(drafts, windows_src, mtp_rt)
    drafts_tar = WORK / "Strata-0.2.25-offline-r1-drafts.tar"
    if drafts_tar.exists():
        drafts_tar.unlink()
    with tarfile.open(drafts_tar, "w") as archive:
        archive.add(drafts.parent / "data", arcname="data")

    produced = [exe, drafts_tar]
    shipped: list[Path] = []
    for item in produced:
        shipped.extend(split_file(item, OUT))
    whole = [f"{sha256(item)}  {item.name}  {item.stat().st_size}" for item in produced]
    listing = "\n".join(whole) + "\n\n# upload pieces (a file at or under 1900 MiB is stored whole)\n" + checksum_lines(shipped)
    (OUT / "SHA256SUMS.txt").write_text(listing, encoding="utf-8")
    print(listing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
