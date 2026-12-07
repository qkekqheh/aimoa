"""AWS Lambda에 올릴 zip을 만든다.

  python scripts/build_lambda_zip.py            # dist/aittaemachum-lambda.zip (외부 패키지 없음)
  python scripts/build_lambda_zip.py --crypto   # 기록 파일 암호화(FAMILY_KEY)에 쓰는 cryptography를 함께 넣는다
                                                #   (Lambda x86_64·Python 3.12용 바이너리를 내려받으므로 인터넷이 필요)
"""
import pathlib
import subprocess
import sys
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "aittaemachum-lambda.zip"
SKIP = {"server.py"}          # SDK를 쓰는 서버는 Lambda에 필요 없다


def main():
    OUT.parent.mkdir(exist_ok=True)
    files = [ROOT / "lambda_function.py"] + sorted(
        p for p in (ROOT / "ttaemachum").glob("*.py") if p.name not in SKIP)
    files += sorted((ROOT / "ttaemachum" / "data").glob("*.json"))      # 미리 내려받은 지역 지원 자료
    extra = []
    if "--crypto" in sys.argv:
        tmp = pathlib.Path(tempfile.mkdtemp())
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(tmp), "--platform", "manylinux2014_x86_64",
                        "--implementation", "cp", "--python-version", "3.12", "--only-binary=:all:", "cryptography>=42"], check=True)
        extra = [(p, p.relative_to(tmp)) for p in sorted(tmp.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for path, arc in [(p, p.relative_to(ROOT)) for p in files] + extra:
            info = zipfile.ZipInfo(str(arc), date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if path.suffix == ".so" else 0o644) << 16
            z.writestr(info, path.read_bytes())
    files += [p for p, _ in extra]
    print(f"{OUT}  ({OUT.stat().st_size:,} bytes, {len(files)} files)")


if __name__ == "__main__":
    main()
