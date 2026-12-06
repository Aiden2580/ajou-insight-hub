"""포스터에 쓰는 글자만 남긴 Pretendard 글꼴(woff2)을 만든다.

포스터 문구를 고친 뒤 새 글자가 생기면 다시 실행한다.

    npm pack pretendard && tar xzf pretendard-*.tgz
    pip install fonttools brotli
    python -m scripts.build_poster_font package/dist/web/static/woff2

Pretendard는 SIL Open Font License 1.1 (https://github.com/orioncactus/pretendard).
"""
import sys
from pathlib import Path

from fontTools import subset

ROOT = Path(__file__).resolve().parent.parent
POSTER = ROOT / "app" / "static" / "poster"
WEIGHTS = {400: "Regular", 500: "Medium", 700: "Bold", 800: "ExtraBold", 900: "Black"}


def main(src_dir: str) -> None:
    text = (POSTER / "index.html").read_text(encoding="utf-8")
    chars = set(text) | {chr(c) for c in range(0x20, 0x7F)} | set("·→←›×…‘’“”~")
    chars = "".join(sorted(c for c in chars if c.isprintable()))
    out = POSTER / "fonts"
    out.mkdir(exist_ok=True)
    for w, name in WEIGHTS.items():
        opts = subset.Options()
        opts.flavor = "woff2"
        opts.layout_features = ["*"]
        font = subset.load_font(str(Path(src_dir) / f"Pretendard-{name}.woff2"), opts)
        sub = subset.Subsetter(opts)
        sub.populate(text=chars)
        sub.subset(font)
        dst = out / f"pretendard-{w}.woff2"
        subset.save_font(font, str(dst), opts)
        print(dst.name, dst.stat().st_size)


if __name__ == "__main__":
    main(sys.argv[1])
