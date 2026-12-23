from pathlib import Path
from PIL import Image, ImageOps
import sys
d=Path(sys.argv[1])
for j in range(2):
 with Image.open(d/f"triptych-{j+1}.jpg") as im:
  w,h=im.size
  if w/h<1.3: raise ValueError(f"Not landscape: {im.size}")
  for i in range(3):
   a,b=round(w*i/3)+4,round(w*(i+1)/3)-4
   panel=im.crop((a,3,b,h-3))
   ImageOps.fit(panel,(900,1600),method=Image.Resampling.LANCZOS).convert("RGB").save(d/f"shot-{j*3+i+1:02}.jpg",quality=94)
