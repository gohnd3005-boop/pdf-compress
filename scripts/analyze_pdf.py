"""Analyze PDF structure to determine compression strategy."""
import sys
import collections
import pikepdf


def analyze(input_path: str):
    print(f"Analyzing: {input_path}")
    pdf = pikepdf.Pdf.open(input_path)
    pages = len(pdf.pages)
    print(f"Pages: {pages}")

    # Check for removable metadata
    root_keys = list(pdf.Root.keys())
    has_pieceinfo = "/PieceInfo" in pdf.Root
    has_ocprops = "/OCProperties" in pdf.Root
    print(f"Root keys: {root_keys}")
    if has_pieceinfo:
        pi_keys = list(pdf.Root.PieceInfo.keys())
        print(f"PieceInfo: {pi_keys} (removable)")
    if has_ocprops:
        print("OCProperties: present (removable)")

    # Categorize streams
    cats = collections.defaultdict(lambda: {"count": 0, "raw": 0, "uncomp": 0})
    image_count = 0

    for obj in pdf.objects:
        if not isinstance(obj, pikepdf.Stream):
            continue
        raw = obj.read_raw_bytes()
        stype = str(obj.get(pikepdf.Name.Type, ""))
        subtype = str(obj.get(pikepdf.Name.Subtype, ""))
        filt = str(obj.get(pikepdf.Name.Filter, ""))

        if subtype == "/Image":
            cat = "image"
            image_count += 1
        elif stype == "/Metadata":
            cat = "metadata"
        elif subtype == "/Form":
            cat = "form_xobject"
        else:
            # Check if it's a font
            cat = "content" if filt else "other"

        cats[cat]["count"] += 1
        cats[cat]["raw"] += len(raw)
        try:
            cats[cat]["uncomp"] += len(obj.read_bytes())
        except Exception:
            pass

    # Count fonts
    font_bytes = 0
    for obj in pdf.objects:
        if isinstance(obj, pikepdf.Dictionary):
            fd = obj.get(pikepdf.Name.FontDescriptor, None)
            if fd is not None:
                for key in ["/FontFile", "/FontFile2", "/FontFile3"]:
                    if key in fd:
                        try:
                            font_bytes += len(fd[key].read_bytes())
                        except Exception:
                            pass

    pdf.close()

    # Report
    total_raw = sum(v["raw"] for v in cats.values())
    print(f"\n{'Category':>15} {'Count':>6} {'Raw MB':>10} {'Uncomp MB':>12}")
    print("-" * 47)
    for cat in sorted(cats, key=lambda c: cats[c]["raw"], reverse=True):
        v = cats[cat]
        print(f"{cat:>15} {v['count']:>6} {v['raw']/1024/1024:>10.1f} {v['uncomp']/1024/1024:>12.1f}")
    print("-" * 47)
    print(f"{'TOTAL':>15} {sum(v['count'] for v in cats.values()):>6} {total_raw/1024/1024:>10.1f}")
    print(f"Font data: {font_bytes/1024/1024:.1f} MB")
    print(f"Images: {image_count}")

    # Recommendation
    content_raw = cats.get("content", {}).get("raw", 0)
    image_raw = cats.get("image", {}).get("raw", 0)

    print("\n--- Recommendation ---")
    if content_raw > total_raw * 0.5:
        print("Content streams dominate → use PyMuPDF rasterization")
        print(f"  Content: {content_raw/1024/1024:.0f}MB of {total_raw/1024/1024:.0f}MB total")
    elif image_raw > total_raw * 0.5:
        print("Images dominate → use pikepdf image recompression")
    else:
        print("Mixed content → try pikepdf recompression first, then rasterization if needed")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python analyze_pdf.py <input.pdf>")
        sys.exit(1)
    analyze(sys.argv[1])
