#!/usr/bin/env bash
# Build one week of the block decks (ders.json: file_prefix, kimlik): parse TR+EN, render TR-EN pptx, notes docx, finalize meta, QA images.
# Usage: bash build2/build_week.sh 01 [out_stem]   (out_stem default: Wnn; Wnn_v2 for the weeks in ders.json "v2_weeks", DİY 402: 01 and 02)
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT"
PFX=$(python3 -c "import sys;sys.path.insert(0,'build2');from course_cfg import CFG;print(CFG.get('file_prefix','DIY402'))")
w=$1
V2=$(python3 -c "import sys;sys.path.insert(0,'build2');from course_cfg import CFG;print('v2' if '$w' in CFG.get('v2_weeks', []) else '')")
if [ -n "$V2" ]; then stem=${2:-W${w}_v2}; else stem=${2:-W$w}; fi
mkdir -p out2/json_tr out2/json out2/pptx out2/notes out2/qa/W$w "out/json" "out/json_tr"
python3 build2/parse2.py src2/weeks_tr/W$w.md out2/json_tr/W$w.json "out/json_tr/W${w}${V2}.json"
python3 build2/parse2.py src2/weeks/W$w.md out2/json/W$w.json "out/json/W${w}${V2}.json"
python3 build2/render2.py out2/json_tr/W$w.json out2/json/W$w.json out2/pptx/${PFX}_${stem}_TR-EN.pptx
python3 build2/notes2.py out2/json_tr/W$w.json out2/json/W$w.json out2/notes/${PFX}_${stem}_Anlatim_Notu_TR-EN.docx
python3 build/finalize_meta.py out2/pptx/${PFX}_${stem}_TR-EN.pptx out2/notes/${PFX}_${stem}_Anlatim_Notu_TR-EN.docx 2>&1 | grep -c "^OK" | sed 's/^/finalize OK files: /'
python3 build2/fix_pptx_app.py out2/pptx/${PFX}_${stem}_TR-EN.pptx
python3 build2/check2.py src2/weeks_tr/W$w.md src2/weeks/W$w.md || true
if [ "$3" != "noqa" ]; then
  cd out2/qa/W$w && rm -f *.png *.pdf
  timeout 240 soffice --headless --convert-to pdf ../../pptx/${PFX}_${stem}_TR-EN.pptx >/dev/null 2>&1
  pdftoppm -r 50 -png ${PFX}_${stem}_TR-EN.pdf p
  python3 - <<EOF
from PIL import Image
import glob, math
files = sorted(glob.glob('p-*.png'))
cols = 2
per = 6
for k in range(0, len(files), per):
    ims = [Image.open(f) for f in files[k:k+per]]
    w, h = ims[0].size
    rows = math.ceil(len(ims) / cols)
    S = Image.new('RGB', (w*cols+10*(cols-1), h*rows+10*(rows-1)), '#888')
    for i, im in enumerate(ims):
        S.paste(im, ((i % cols)*(w+10), (i // cols)*(h+10)))
    S.save(f'sheet{k//per+1}.png')
print('sheets:', math.ceil(len(files)/per))
EOF
fi
cd "$ROOT" && md5sum out2/pptx/${PFX}_${stem}_TR-EN.pptx out2/notes/${PFX}_${stem}_Anlatim_Notu_TR-EN.docx | cut -c1-12,33-
