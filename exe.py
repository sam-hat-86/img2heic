import os
import sys
import subprocess
import customtkinter

TARGET_SCRIPT = "app.py"
OUTPUT_NAME = "HEICStudio"

def build():
    ctk_path = os.path.dirname(customtkinter.__file__)

    cmd = [
        sys.executable,
        "-m", "nuitka",
        "--standalone",
        "--onefile",
        "--windows-console-mode=disable",
        "--enable-plugin=tk-inter",
        f"--include-data-dir={ctk_path}=customtkinter",
        "--include-package=pillow_heif",
        "--include-package=send2trash",
        f"--output-filename={OUTPUT_NAME}.exe",
        "--assume-yes-for-downloads",
        "--remove-output",
        TARGET_SCRIPT
    ]

    print("=" * 60)
    print(f"ビルドを開始します: {TARGET_SCRIPT} -> {OUTPUT_NAME}.exe")
    print("=" * 60)

    try:
        subprocess.run(cmd, check=True)
        print("\n" + "=" * 60)
        print(f"ビルドが正常に完了しました: {OUTPUT_NAME}.exe")
        print("=" * 60)
    except subprocess.CalledProcessError as e:
        print(f"\nビルド中にエラーが発生しました (終了コード: {e.returncode})", file=sys.stderr)
        sys.exit(e.returncode)

if __name__ == "__main__":
    build()