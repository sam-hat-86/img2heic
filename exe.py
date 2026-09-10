import os
import sys
import subprocess
import shutil

TARGET_SCRIPT = "app.py"
OUTPUT_NAME = "HEICStudio"

REQUIRED_PACKAGES = [
    "nuitka",
    "zstandard",
    "customtkinter",
    "Pillow",
    "pillow-heif",
    "send2trash"
]

def run_build():
    current_dir_wsl = os.path.abspath(os.getcwd())

    # WSLパスをWindowsパス形式 (\\wsl$\... または ドライブレター形式) に変換
    try:
        current_dir_win = subprocess.check_output(
            ["wslpath", "-w", current_dir_wsl],
            text=True
        ).strip()
    except Exception as e:
        print(f"[エラー] wslpath の実行に失敗しました: {e}", file=sys.stderr)
        sys.exit(1)

    # 既存のビルド成果物やキャッシュディレクトリをクリーンアップ
    for target in [f"{OUTPUT_NAME}.build", f"{OUTPUT_NAME}.dist", f"{OUTPUT_NAME}.exe"]:
        p = os.path.join(current_dir_wsl, target)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.isfile(p):
            try:
                os.remove(p)
            except Exception:
                pass

    print("=" * 60)
    print(f"WSLからWindows側のPython環境を呼び出してビルドを実行します")
    print(f"対象ディレクトリ: {current_dir_win}")
    print("=" * 60)

    pkg_list_str = " ".join(REQUIRED_PACKAGES)

    ps_commands = [
        f'Set-Location -LiteralPath "{current_dir_win}"',
        f'Write-Host ">>> Windows側Pythonパッケージの確認・インストール中..." -ForegroundColor Cyan',
        f'python -m pip install --upgrade {pkg_list_str}',
        '$ctkPath = python -c "import os, customtkinter; print(os.path.dirname(customtkinter.__file__))"',
        f'Write-Host ">>> NuitkaによるEXEビルドを開始します..." -ForegroundColor Cyan',
        (
            f'python -m nuitka '
            f'--standalone '
            f'--onefile '
            f'--windows-console-mode=disable '
            f'--enable-plugin=tk-inter '
            f'--include-data-dir="$ctkPath=customtkinter" '
            f'--include-package=pillow_heif '
            f'--include-package=send2trash '
            f'--output-filename="{OUTPUT_NAME}.exe" '
            f'--assume-yes-for-downloads '
            f'"{TARGET_SCRIPT}"'
        )
    ]

    full_ps_command = "; ".join(ps_commands)

    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", full_ps_command],
            check=True
        )
        print("\n" + "=" * 60)
        print(f"ビルドが正常に完了しました: {OUTPUT_NAME}.exe")
        print("=" * 60)
    except subprocess.CalledProcessError as e:
        print(f"\n[エラー] ビルド処理が失敗しました (終了コード: {e.returncode})", file=sys.stderr)
        sys.exit(e.returncode)

if __name__ == "__main__":
    run_build()