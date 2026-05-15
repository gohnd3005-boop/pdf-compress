---
name: pdf-compress
description: Compress large PDF files to under 100MB. Use when the user has a PDF larger than 100MB, wants to shrink a PDF, reduce PDF file size, or compress a PDF for email/upload. Handles both image-heavy PDFs and vector/content-stream-heavy PDFs by analyzing structure first, then choosing the right compression strategy.
---

# PDF Compression

Compress oversized PDFs (typically >100MB) to manageable sizes while preserving visual quality.

## Parameter selection (read user intent first)

Before starting, parse the user's request for quality/size cues and pick preset parameters. This avoids unnecessary grid search.

| User says (CN/EN) | Intent | DPI | JPEG Q | Est. output |
|---|---|---|---|---|
| 清晰/高清/high quality/尽量清晰/画质优先 | quality-first | 150 | 60 | ~100MB |
| (no preference stated) | balanced | 133 | 50 | ~85MB |
| 小/small/尽量小/最小/极限压缩/size-first | size-first | 100 | 30 | ~50MB |

**Custom target size:** If the user says "压缩到 X MB 以下" or "under X MB", set `target_mb = X` and use the test grid to find the best DPI+Q that fits. Adjust the test ranges accordingly:
- Target > 80MB → test DPI [150, 133, 110], Q [60, 50, 40]
- Target 50-80MB → test DPI [133, 110, 90], Q [50, 40, 30]
- Target < 50MB → test DPI [110, 90, 72], Q [40, 30, 20]

**Always tell the user** which preset you picked and why, so they can override if needed.

## Workflow

### Step 1: Check file size

```bash
ls -lh "<input.pdf>"
```

If already under 100MB, no action needed. If over, proceed.

### Step 2: Install dependencies (if needed)

```bash
pip install pikepdf PyMuPDF Pillow
```

### Step 3: Analyze PDF structure

Run `scripts/analyze_pdf.py <input.pdf>`. This reports:
- Page count
- Total images and their combined size
- Content stream size (compressed and uncompressed)
- Font data size
- Whether PieceInfo/OCProperties exist

The analysis tells you which strategy to use:
- **Images dominate** → use pikepdf image recompression (recompress images in-place)
- **Content streams dominate** (our case: 286MB of 316MB) → rasterize pages to JPEG via PyMuPDF

### Step 4: Test compression parameters (content-stream-heavy PDFs only)

For content-stream-heavy PDFs, rasterization is the only effective method. The trade-off: text becomes non-selectable, but vector-heavy pages shrink dramatically.

If the user expressed a clear intent (quality/size), **skip the grid search** and use the preset directly. Only run the test grid when:
- The user gave a custom target size (need to find the right combo)
- The preset estimate looks risky (file has unusually large pages)

When testing, narrow the DPI and Q ranges based on the intent from the table above (don't test all combinations blindly). Test on 5 pages:

```python
import fitz, os

input_path = "<input.pdf>"
doc = fitz.open(input_path)
test_pages = 5
target_mb = <from user intent or 95 as default>

# Pick test ranges based on intent — see table above
for dpi in [150, 133, 110]:     # adjust to intent
    for jpg_q in [60, 50, 40]:   # adjust to intent
        new_doc = fitz.open()
        total_img = 0
        for i in range(min(test_pages, len(doc))):
            pix = doc[i].get_pixmap(dpi=dpi)
            img_bytes = pix.tobytes("jpg", jpg_q)
            total_img += len(img_bytes)
            new_page = new_doc.new_page(width=doc[i].rect.width, height=doc[i].rect.height)
            new_page.insert_image(new_page.rect, stream=img_bytes)
        new_doc.close()
        est_total = (total_img / test_pages) * len(doc) / (1024*1024)
        print(f"DPI={dpi} Q={jpg_q} -> est {est_total:.0f}MB")
        if est_total < target_mb:
            print("  ^ GOOD CANDIDATE")
doc.close()
```

Pick the highest DPI + quality combination that stays under the target.

### Step 5: Full compression

Run `scripts/compress_pdf.py <input.pdf> <output.pdf> [--dpi 133] [--quality 50]`.

This rasterizes every page to JPEG at the chosen DPI and quality, then saves a new PDF with deflate compression and garbage collection.

For 800+ page PDFs this takes several minutes. Use background execution:

```bash
python scripts/compress_pdf.py "<input.pdf>" "<output.pdf>" --dpi 133 --quality 50
```

### Step 6: Verify

```bash
ls -lh "<output.pdf>"
```

Confirm the output is under the target size. If still too large, reduce DPI or quality and re-run.

## Strategy selection

| Dominant space use | Method | Preserves text? | Typical reduction |
|---|---|---|---|
| Images (JPEG/PNG) | pikepdf image recompression | Yes | 30-50% |
| Content streams (vectors) | PyMuPDF rasterization | No | 60-80% |

Our reference case: 316MB, 819-page PDF with 286MB of FlateDecode content streams → DPI=133, JPEG Q=50 → 85MB (73% reduction).

## Notes

- Rasterization is lossy and makes text non-selectable. Always inform the user of this trade-off.
- Keep the original file. Name the output `<original>_compressed.pdf`.
- Clean up temporary test files after verification.
