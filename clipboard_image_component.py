from __future__ import annotations

import base64
import io
import os
from dataclasses import dataclass

import streamlit.components.v1 as components
from PIL import Image


@dataclass
class PastedImage:
    image: Image.Image | None = None


_FRONTEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".clipboard_image_component")
os.makedirs(_FRONTEND_DIR, exist_ok=True)

_INDEX_HTML = r"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body { margin: 0; font-family: "Google Sans", "Segoe UI", sans-serif; }
    .wrap { display: flex; flex-direction: column; gap: 6px; }
    button {
      height: 40px;
      border: 0;
      border-radius: 8px;
      background: #3498db;
      color: #ffffff;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }
    button:hover { background: #2980b9; }
    #status { min-height: 18px; color: #5f6368; font-size: 12px; }
  </style>
</head>
<body>
  <div class="wrap">
    <button id="pasteButton" type="button">클립보드에서 붙여넣기</button>
    <div id="status"></div>
  </div>
  <script src="./streamlit-component-lib.js"></script>
  <script>
    Streamlit.setComponentReady();
    Streamlit.setFrameHeight(72);

    const statusEl = document.getElementById("status");
    const button = document.getElementById("pasteButton");

    function sendImage(blob) {
      if (!blob) {
        statusEl.textContent = "클립보드에 이미지가 없습니다.";
        return;
      }
      const reader = new FileReader();
      reader.onload = function () {
        Streamlit.setComponentValue({
          data_url: reader.result,
          name: "clipboard-image"
        });
        statusEl.textContent = "이미지를 등록했습니다.";
      };
      reader.onerror = function () {
        statusEl.textContent = "이미지를 읽지 못했습니다.";
      };
      reader.readAsDataURL(blob);
    }

    async function readClipboard() {
      try {
        if (!navigator.clipboard || !navigator.clipboard.read) {
          statusEl.textContent = "브라우저에서 클립보드 읽기를 지원하지 않습니다.";
          return;
        }
        const items = await navigator.clipboard.read();
        for (const item of items) {
          const imageType = item.types.find(function (type) {
            return type.indexOf("image/") === 0;
          });
          if (imageType) {
            sendImage(await item.getType(imageType));
            return;
          }
        }
        statusEl.textContent = "클립보드에 이미지가 없습니다.";
      } catch (error) {
        statusEl.textContent = "클립보드 권한이 필요합니다. 다시 클릭하거나 Ctrl+V를 누르세요.";
      }
    }

    button.addEventListener("click", readClipboard);
    document.addEventListener("paste", function (event) {
      const items = event.clipboardData ? event.clipboardData.items : [];
      for (let i = 0; i < items.length; i++) {
        if (items[i].type.indexOf("image/") === 0) {
          event.preventDefault();
          sendImage(items[i].getAsFile());
          return;
        }
      }
      statusEl.textContent = "클립보드에 이미지가 없습니다.";
    });
  </script>
</body>
</html>
"""

_COMPONENT = components.declare_component(
    "clipboard_image_uploader",
    path=_FRONTEND_DIR,
)

_INDEX_PATH = os.path.join(_FRONTEND_DIR, "index.html")
_STREAMLIT_LIB_PATH = os.path.join(_FRONTEND_DIR, "streamlit-component-lib.js")
if not os.path.exists(_INDEX_PATH) or open(_INDEX_PATH, "rb").read().decode("utf-8") != _INDEX_HTML:
    with open(_INDEX_PATH, "w", encoding="utf-8") as index_file:
        index_file.write(_INDEX_HTML)

if not os.path.exists(_STREAMLIT_LIB_PATH):
    import streamlit as st
    package_dir = os.path.dirname(st.components.v1.__file__)
    candidates = [
        os.path.join(package_dir, "lib", "streamlit-component-lib.js"),
        os.path.join(package_dir, "frontend", "streamlit-component-lib.js"),
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            import shutil
            shutil.copy2(candidate, _STREAMLIT_LIB_PATH)
            break


def paste_image(key: str) -> PastedImage:
    value = _COMPONENT(key=key)
    if not isinstance(value, dict) or not value.get("data_url"):
        return PastedImage()

    data_url = value["data_url"]
    try:
        header, encoded = data_url.split(",", 1)
        if ";base64" not in header:
            return PastedImage()
        image_bytes = base64.b64decode(encoded)
        image = Image.open(io.BytesIO(image_bytes))
        image.load()
        return PastedImage(image=image.convert("RGBA").convert("RGB"))
    except (ValueError, TypeError, base64.binascii.Error, OSError):
        return PastedImage()
