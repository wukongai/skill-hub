#!/bin/bash
# Skill Hub · user-only startup. No shell profile, global installation or privilege changes.
set -eu
umask 077
cd "$(dirname "$0")"
wheel='@WHEEL@'
digest='@HASH@'
cache="$HOME/.local/share/skill-hub"
runtime="$cache/runtime-$digest"
export PATH="$PATH:$HOME/.local/bin"
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
fail() { printf '\n%s\n' "$1"; exit 1; }
checksum() {
  local actual
  if command -v shasum >/dev/null; then
    actual=$(shasum -a 256 "$1") || return 1
  elif command -v sha256sum >/dev/null; then
    actual=$(sha256sum "$1") || return 1
  else
    fail "缺少 SHA-256 校验工具。请按「开始使用.html」准备环境。"
  fi
  [ "${actual%% *}" = "$2" ]
}
[ -f "$wheel" ] || fail "未找到安装文件。请完整解压 ZIP，保留同一文件夹中的所有文件。"
checksum "$wheel" "$digest" || fail "安装文件校验失败。请从公开发布页重新下载完整安装包。"
start() {
  echo '正在打开 Skill Hub · @MODE@。请保留终端窗口，按 Ctrl+C 可以停止。'
  exec "$runtime/bin/python" -I -u -m skillhub.cli serve @FLAGS@--port 0
}
if [ -x "$runtime/bin/python" ] && [ -f "$runtime/.complete" ]; then start; fi
[ ! -e "$runtime" ] || fail "本版专用运行环境不完整。请按「开始使用.html」里的修复步骤操作，个人技能不受影响。"
mkdir -p "$cache"
work=$(mktemp -d "$cache/setup.XXXXXXXX")
cleanup() { case "$work" in "$cache"/setup.????????) rm -rf -- "$work" ;; esac; }
trap cleanup EXIT
tool=$(type -P uv || true)
if [ -z "$tool" ]; then
  case "$(uname -s):$(uname -m)" in
    Darwin:arm64)
      url='https://files.pythonhosted.org/packages/ba/c7/7d01be259a47d42fa9e80adcb7a829d81e7c376aa8fa1b714f31d7dfc226/uv-0.11.3-py3-none-macosx_11_0_arm64.whl'
      expected='71f5d0b9e73daa5d8a7e2db3fa2e22a4537d24bb4fe78130db797280280d4edc' ;;
    Darwin:x86_64)
      url='https://files.pythonhosted.org/packages/7a/4b/c44fd3fbc80ac2f81e2ad025d235c820aac95b228076da85be3f5d509781/uv-0.11.3-py3-none-macosx_10_12_x86_64.whl'
      expected='d2b3b0fa1693880ca354755c216ae1c65dd938a4f1a24374d0c3f4b9538e0ee6' ;;
    Linux:x86_64)
      url='https://files.pythonhosted.org/packages/4e/be/7c66d350f833eb437f9aa0875655cc05e07b441e3f4a770f8bced56133f7/uv-0.11.3-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl'
      expected='0fde893b5ab9f6997fe357138e794bac09d144328052519fbbe2e6f72145e457' ;;
    Linux:aarch64|Linux:arm64)
      url='https://files.pythonhosted.org/packages/9a/71/fffcd890290a4639a3799cf3f3e87947c10d1b0de19eba3cf837cb418dd8/uv-0.11.3-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.musllinux_1_1_aarch64.whl'
      expected='55ba578752f29a3f2b22879b22a162edad1454e3216f3ca4694fdbd4093a6822' ;;
    *) fail "当前处理器没有自动准备包，请先按「开始使用.html」安装 uv。" ;;
  esac
  command -v curl >/dev/null && command -v unzip >/dev/null || fail "请先准备 curl 和 unzip，或按「开始使用.html」安装 uv。"
  echo "首次使用将从 PyPI 下载并校验 uv 0.11.3，按需准备 Python 和依赖。"
  echo "只写入当前用户目录，无需管理员权限，不更改系统 Python。"
  printf '按回车开始，输入 n 取消 > '
  IFS= read -r reply || fail "未收到确认。请在终端重新打开。"
  case "$reply" in ''|Y|y|yes|YES) ;; *) echo "已取消。需要时可重新打开。"; exit 0 ;; esac
  curl --fail --location --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 240 --retry 2 --show-error --progress-bar -o "$work/uv.whl" "$url" || fail "下载未完成。请检查网络后重试，或在开始使用页面查看手动安装。"
  checksum "$work/uv.whl" "$expected" || fail "uv 校验失败，已停止。请检查网络并重新获取官方安装包。"
  unzip -p "$work/uv.whl" '*/scripts/uv' > "$work/uv" || fail "无法解压运行工具，请重新下载。"
  chmod 700 "$work/uv"
  tool="$work/uv"
fi
echo "正在准备本版独立运行环境。首次可能需要联网，请稍候…"
export UV_PYTHON_INSTALL_DIR="$cache/python" UV_CACHE_DIR="$cache/uv-cache"
"$tool" venv --no-config --python '>=3.10,<3.15' "$work/env" || fail "未能准备 Python。请检查网络，或准备 Python 3.10–3.14 后重试。"
"$tool" pip install --no-config --python "$work/env/bin/python" --only-binary :all: "./$wheel" || fail "依赖准备失败。请检查网络后重新双击，详见「开始使用.html」。"
"$work/env/bin/python" -I -u -m skillhub.cli --help >/dev/null || fail "运行环境自检失败，请从公开发布页核对版本。"
printf '%s\n' "$digest" > "$work/env/.complete"
if [ ! -d "$runtime" ]; then mv "$work/env" "$runtime"; fi
cleanup
trap - EXIT
start
