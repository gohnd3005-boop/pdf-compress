"""Compress a PDF by rasterizing pages to JPEG images.

Use this when content streams (not images) dominate the file size.
This is lossy — text will no longer be selectable.
"""
import argparse
import os
import fitz


def compress(input_path: str, output_path: str, dpi: int = 133, jpeg_quality: int = 50):
    print(f"Input:  {input_path}")
    print(f"Output: {output_path}")
    print(f"DPI: {dpi}, JPEG quality: {jpeg_quality}")

    doc = fitz.open(input_path)
    total_pages = len(doc)
    orig_size = os.path.getsize(input_path) / (1024 * 1024)
    print(f"Pages: {total_pages}, Original size: {orig_size:.1f} MB")

    new_doc = fitz.open()

    for i in range(total_pages):
        page = doc[i]
        pix = page.get_pixmap(dpi=dpi)
        img_bytes = pix.tobytes("jpg", jpeg_quality)
        new_page = new_doc.new_page(width=page.rect.width, height=page.rect.height)
        new_page.insert_image(new_page.rect, stream=img_bytes)

        if (i + 1) % 50 == 0 or i == 0:
            print(f"  Page {i + 1}/{total_pages}")

    print("Saving...")
    new_doc.save(output_path, deflate=True, garbage=4)
    new_doc.close()
    doc.close()

    new_size = os.path.getsize(output_path) / (1024 * 1024)
    reduction = (1 - new_size / orig_size) * 100
    print(f"Done: {orig_size:.1f} MB → {new_size:.1f} MB ({reduction:.1f}% reduction)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compress PDF via rasterization")
    parser.add_argument("input", help="Input PDF path")
    parser.add_argument("output", help="Output PDF path")
    parser.add_argument("--dpi", type=int, default=133, help="Render DPI (default: 133)")
    parser.add_argument("--quality", type=int, default=50, help="JPEG quality 1-100 (default: 50)")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: input file not found: {args.input}")
        exit(1)

    compress(args.input, args.output, args.dpi, args.quality)
