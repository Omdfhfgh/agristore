"""
Modern App Icon Generator for 'المخزن'
Generates:
1. assets/app_icon.svg
2. assets/app_icon.png (256x256)
3. assets/app_icon.ico (Windows multi-resolution icon)
4. assets/icons/app_icon.svg
"""
from __future__ import annotations
import os
from PySide2.QtGui import QImage, QPainter
from PySide2.QtSvg import QSvgRenderer
from PySide2.QtCore import QByteArray
from PIL import Image

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(ROOT_DIR, "assets")
ICONS_DIR = os.path.join(ASSETS_DIR, "icons")

# 3D Isometric Package Cube matching Screenshot 2 title bar
APP_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <defs>
    <!-- Top Face Gradient (Warm Golden Orange) -->
    <linearGradient id="topGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFD166" />
      <stop offset="100%" stop-color="#FF9800" />
    </linearGradient>
    <!-- Left Face Gradient (Crimson / Coral Red) -->
    <linearGradient id="leftGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#FF5252" />
      <stop offset="100%" stop-color="#D32F2F" />
    </linearGradient>
    <!-- Right Face Gradient (Vibrant Blue) -->
    <linearGradient id="rightGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#2196F3" />
      <stop offset="100%" stop-color="#0D47A1" />
    </linearGradient>
  </defs>

  <!-- 3D Isometric Cube -->
  <!-- Top Face -->
  <polygon points="128,24 232,84 128,144 24,84" fill="url(#topGrad)"/>
  <!-- Top Flap Detail -->
  <polygon points="128,24 176,51 128,78 80,51" fill="#FFE082" opacity="0.6"/>

  <!-- Left Face -->
  <polygon points="24,84 128,144 128,236 24,176" fill="url(#leftGrad)"/>

  <!-- Right Face -->
  <polygon points="232,84 128,144 128,236 232,176" fill="url(#rightGrad)"/>
</svg>"""

def build_app_icons():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    os.makedirs(ICONS_DIR, exist_ok=True)

    svg_app_path = os.path.join(ASSETS_DIR, "app_icon.svg")
    with open(svg_app_path, "w", encoding="utf-8") as f:
        f.write(APP_ICON_SVG.strip())

    with open(os.path.join(ICONS_DIR, "app_icon.svg"), "w", encoding="utf-8") as f:
        f.write(APP_ICON_SVG.strip())

    renderer = QSvgRenderer(QByteArray(APP_ICON_SVG.encode("utf-8")))
    img = QImage(256, 256, QImage.Format_ARGB32)
    img.fill(0)
    painter = QPainter(img)
    renderer.render(painter)
    painter.end()

    png_path = os.path.join(ASSETS_DIR, "app_icon.png")
    img.save(png_path, "PNG")

    pil_img = Image.open(png_path)
    ico_path = os.path.join(ASSETS_DIR, "app_icon.ico")
    pil_img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    )

    print(f"[OK] Generated {svg_app_path}")
    print(f"[OK] Generated {png_path}")
    print(f"[OK] Generated {ico_path}")

if __name__ == "__main__":
    build_app_icons()
