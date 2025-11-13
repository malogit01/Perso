import json
import os
import webview
import bottle
import threading
import pathlib
import platform
import subprocess
from PIL import Image
import base64
from io import BytesIO
import win32gui
import win32ui
import win32con
import mimetypes
import ctypes
from ctypes import wintypes

SHORTCUTS_FILE = "shortcuts.json"
THEME_FILE = "theme.json"
CUSTOM_THEMES_FILE = "custom_themes.json"

# Small transparent placeholder (1x1 GIF) used when no valid icon is available
DEFAULT_ICON = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=='

def load_shortcuts():
    if os.path.exists(SHORTCUTS_FILE):
        try:
            with open(SHORTCUTS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return []
    return []

def save_shortcuts(shortcuts):
    with open(SHORTCUTS_FILE, "w", encoding="utf-8") as f:
        json.dump(shortcuts, f, indent=2, ensure_ascii=False)

def load_theme():
    if os.path.exists(THEME_FILE):
        try:
            with open(THEME_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return None
    return None

def save_theme(theme):
    with open(THEME_FILE, "w", encoding="utf-8") as f:
        json.dump(theme, f, indent=2, ensure_ascii=False)

def load_custom_themes():
    if os.path.exists(CUSTOM_THEMES_FILE):
        try:
            with open(CUSTOM_THEMES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return []
    return []

def save_custom_themes(themes):
    with open(CUSTOM_THEMES_FILE, "w", encoding="utf-8") as f:
        json.dump(themes, f, indent=2, ensure_ascii=False)

class Api:
    def __init__(self):
        self.shortcuts = load_shortcuts()
        self.custom_themes = load_custom_themes()
        # Sanitize stored shortcuts on startup and persist fixes
        try:
            changed = False
            for i, sc in enumerate(self.shortcuts):
                icon = sc.get('icon')
                path = sc.get('path')
                # If stored icon is a data URI, check its actual pixel size and
                # re-extract from the executable when the stored image is too small.
                recompute = False
                if isinstance(icon, str) and icon.startswith('data:') and path and os.path.exists(path):
                    try:
                        header, b64 = icon.split(',', 1)
                        raw = base64.b64decode(b64)
                        img = Image.open(BytesIO(raw))
                        w, h = img.size
                        # If either dimension is smaller than 80px, prefer re-extract
                        if w < 80 or h < 80:
                            recompute = True
                    except Exception:
                        recompute = True

                # If icon is a local path (unlikely) convert it
                if isinstance(icon, str) and os.path.exists(icon):
                    data_uri = self._path_to_data_uri(icon)
                    if data_uri:
                        self.shortcuts[i]['icon'] = data_uri
                        changed = True
                        continue

                if recompute and path and os.path.exists(path):
                    new_icon = self.get_file_icon(path)
                    if new_icon:
                        self.shortcuts[i]['icon'] = new_icon
                        changed = True
                        continue

                # Fallback: ensure we have a valid icon data URI
                if not (isinstance(self.shortcuts[i].get('icon'), str) and self.shortcuts[i].get('icon').startswith('data:')):
                    self.shortcuts[i]['icon'] = DEFAULT_ICON
                    changed = True

            if changed:
                save_shortcuts(self.shortcuts)
        except Exception as e:
            print(f"Error sanitizing stored shortcuts: {e}")

    def _path_to_data_uri(self, path):
        try:
            if not os.path.exists(path):
                return None
            mime, _ = mimetypes.guess_type(path)
            if not mime:
                mime = 'application/octet-stream'
            with open(path, 'rb') as f:
                data = base64.b64encode(f.read()).decode()
                return f"data:{mime};base64,{data}"
        except Exception as e:
            print(f"Error converting path to data uri: {e}")
            return None

    def get_file_icon(self, file_path):
        """Extract icon from file and convert to base64.
        We extract at a large size then downscale with a high-quality filter to reduce pixelation.
        """
        """Extract icon from file and convert to base64.
        Try multiple extraction strategies (Shell SHGetFileInfo, then ExtractIconEx) and
        render the HICON to a bitmap at a large size, then downscale to improve quality.
        """
        try:
            # Prepare sizes: extract at high resolution then downscale to a larger final size
            extract_size = 512
            final_size = 256

            hicon = None

            # Try: IShellItemImageFactory -> GetImage (better quality for complex icon resources)
            try:
                # Constants and GUID
                SIIGBF_BIGGERSIZEOK = 0x00000001
                SIIGBF_RESIZETOFIT = 0x00000000
                CLSID_IShellItemImageFactory = ctypes.c_char_p

                # Define SIZE struct
                class SIZE(ctypes.Structure):
                    _fields_ = [("cx", ctypes.c_int), ("cy", ctypes.c_int)]

                # IID of IShellItemImageFactory
                IID_IShellItemImageFactory = ctypes.c_char * 16
                # Use GUID bytes for {bcc18b79-ba16-442f-80c4-8a59c30c463b}
                try:
                    # Try using Python's GUID helper if available
                    from uuid import UUID
                    iid = UUID('{bcc18b79-ba16-442f-80c4-8a59c30c463b}').bytes_le
                except Exception:
                    iid = None

                # Prepare output pointer
                pfi = ctypes.c_void_p()
                shcreate = ctypes.windll.shell32.SHCreateItemFromParsingName
                shcreate.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
                # Call SHCreateItemFromParsingName requesting IShellItemImageFactory
                if iid is not None:
                    iid_buf = (ctypes.c_ubyte * len(iid)).from_buffer_copy(iid)
                    # Build a GUID structure for QueryInterface style
                    class GUID(ctypes.Structure):
                        _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]
                    guid = GUID.from_buffer_copy(iid)
                    hr = shcreate(str(file_path), None, ctypes.byref(guid), ctypes.byref(pfi))
                else:
                    hr = -1

                if hr == 0 and pfi:
                    # Get pointer to vtable
                    vtable = ctypes.cast(pfi, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))
                    # GetImage is the 4th method after IUnknown (index 3)
                    get_image_ptr = vtable[0][3]
                    GetImageProto = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, SIZE, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))
                    GetImage = GetImageProto(get_image_ptr)
                    hbmp = ctypes.c_void_p()
                    size_struct = SIZE(final_size, final_size)
                    flags = SIIGBF_BIGGERSIZEOK | SIIGBF_RESIZETOFIT
                    try:
                        res = GetImage(pfi, size_struct, flags, ctypes.byref(hbmp))
                        if res == 0 and hbmp:
                            # Convert HBITMAP to PNG via GetDIBits
                            hdc = ctypes.windll.user32.GetDC(0)
                            memdc = ctypes.windll.gdi32.CreateCompatibleDC(hdc)
                            old = ctypes.windll.gdi32.SelectObject(memdc, hbmp)

                            class BITMAPINFOHEADER(ctypes.Structure):
                                _fields_ = [
                                    ("biSize", ctypes.c_uint32),
                                    ("biWidth", ctypes.c_int32),
                                    ("biHeight", ctypes.c_int32),
                                    ("biPlanes", ctypes.c_uint16),
                                    ("biBitCount", ctypes.c_uint16),
                                    ("biCompression", ctypes.c_uint32),
                                    ("biSizeImage", ctypes.c_uint32),
                                    ("biXPelsPerMeter", ctypes.c_int32),
                                    ("biYPelsPerMeter", ctypes.c_int32),
                                    ("biClrUsed", ctypes.c_uint32),
                                    ("biClrImportant", ctypes.c_uint32),
                                ]

                            class BITMAPINFO(ctypes.Structure):
                                _fields_ = [("bmiHeader", BITMAPINFOHEADER)]

                            bmi = BITMAPINFO()
                            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
                            bmi.bmiHeader.biWidth = final_size
                            bmi.bmiHeader.biHeight = -final_size  # top-down
                            bmi.bmiHeader.biPlanes = 1
                            bmi.bmiHeader.biBitCount = 32
                            bmi.bmiHeader.biCompression = 0  # BI_RGB

                            # First call to get buffer size
                            GetDIBits = ctypes.windll.gdi32.GetDIBits
                            GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), ctypes.c_uint]
                            # Call with None to get size
                            buf_size = GetDIBits(memdc, hbmp, 0, final_size, None, ctypes.byref(bmi), 0)
                            if buf_size and buf_size > 0:
                                buffer = ctypes.create_string_buffer(buf_size)
                                res2 = GetDIBits(memdc, hbmp, 0, final_size, buffer, ctypes.byref(bmi), 0)
                                if res2 and res2 > 0:
                                    # Create PIL image from BGRA buffer
                                    img = Image.frombuffer('BGRA', (final_size, final_size), buffer, 'raw', 'BGRA', 0, 1)
                                    img = img.convert('RGBA')
                                    buffered = BytesIO()
                                    img.save(buffered, format='PNG')
                                    # Cleanup
                                    ctypes.windll.gdi32.SelectObject(memdc, old)
                                    ctypes.windll.gdi32.DeleteDC(memdc)
                                    ctypes.windll.user32.ReleaseDC(0, hdc)
                                    ctypes.windll.gdi32.DeleteObject(hbmp)
                                    try:
                                        # Release COM object
                                        ctypes.windll.ole32.CoTaskMemFree(pfi)
                                    except Exception:
                                        pass
                                    return f"data:image/png;base64,{base64.b64encode(buffered.getvalue()).decode()}"
                    except Exception:
                        pass
            except Exception:
                pass

            # First try: SHGetFileInfo via ctypes to get system icon (can return proper large icons)
            try:
                class SHFILEINFO(ctypes.Structure):
                    _fields_ = [
                        ("hIcon", wintypes.HICON),
                        ("iIcon", ctypes.c_int),
                        ("dwAttributes", wintypes.DWORD),
                        ("szDisplayName", wintypes.WCHAR * 260),
                        ("szTypeName", wintypes.WCHAR * 80),
                    ]

                SHGFI_ICON = 0x000000100
                SHGFI_LARGEICON = 0x000000000
                shfi = SHFILEINFO()
                res = ctypes.windll.shell32.SHGetFileInfoW(str(file_path), 0, ctypes.byref(shfi), ctypes.sizeof(shfi), SHGFI_ICON | SHGFI_LARGEICON)
                if res:
                    hicon = shfi.hIcon
            except Exception:
                hicon = None

            # Fallback: ExtractIconEx
            if not hicon:
                try:
                    large, small = win32gui.ExtractIconEx(file_path, 0)
                    if large:
                        hicon = large[0]
                    elif small:
                        hicon = small[0]
                except Exception:
                    hicon = None

            if not hicon:
                return ""

            # Render HICON into a DIB via win32
            try:
                # Acquire screen DC handle so we can release it later
                screen_dc_handle = win32gui.GetDC(0)
                hdc = win32ui.CreateDCFromHandle(screen_dc_handle)
                memdc = hdc.CreateCompatibleDC()

                bmp = win32ui.CreateBitmap()
                bmp.CreateCompatibleBitmap(hdc, extract_size, extract_size)
                oldbmp = memdc.SelectObject(bmp)

                # Fill with white background to avoid fully transparent images
                brush = win32gui.GetStockObject(win32con.WHITE_BRUSH)
                win32gui.FillRect(memdc.GetSafeHdc(), (0, 0, extract_size, extract_size), brush)

                # Draw icon into the DC scaled to extract_size
                win32gui.DrawIconEx(memdc.GetSafeHdc(), 0, 0, hicon, extract_size, extract_size, 0, 0, 0x0003)

                # Get bitmap bits and convert to PIL image
                bmpstr = bmp.GetBitmapBits(True)
                img = Image.frombuffer('RGBA', (extract_size, extract_size), bmpstr, 'raw', 'BGRA', 0, 1)

                # Downscale with good filter
                img = img.resize((final_size, final_size), Image.LANCZOS)

                # Cleanup GDI objects
                try:
                    win32gui.DestroyIcon(hicon)
                except Exception:
                    pass
                # Restore previous bitmap into DC
                try:
                    memdc.SelectObject(oldbmp)
                except Exception:
                    pass
                # Properly delete the HBITMAP object by handle (PyCBitmap has no DeleteObject method)
                try:
                    hbmp = int(bmp.GetHandle())
                    if hbmp:
                        win32gui.DeleteObject(hbmp)
                except Exception:
                    pass
                # Delete DC objects
                try:
                    memdc.DeleteDC()
                except Exception:
                    pass
                try:
                    hdc.DeleteDC()
                except Exception:
                    pass
                # Release the screen DC handle we acquired
                try:
                    win32gui.ReleaseDC(0, screen_dc_handle)
                except Exception:
                    pass

                buffered = BytesIO()
                img.save(buffered, format="PNG")
                return f"data:image/png;base64,{base64.b64encode(buffered.getvalue()).decode()}"
            except Exception as e:
                print(f"Erreur lors du rendu de l'icône: {e}")
                try:
                    win32gui.DestroyIcon(hicon)
                except Exception:
                    pass
                return ""
        except Exception as e:
            print(f"Error getting icon: {e}")
            return ""
        except Exception as e:
            print(f"Error getting icon: {e}")
            return ""

    def getShortcuts(self):
        try:
            # Return a sanitized copy so frontend never receives invalid icon URLs
            sanitized = []
            for sc in self.shortcuts:
                item = dict(sc)
                icon = item.get('icon')
                # Valid data URI
                if icon and isinstance(icon, str) and icon.startswith('data:'):
                    pass
                # If icon is a local path, convert to data URI
                elif icon and isinstance(icon, str) and os.path.exists(icon):
                    data_uri = self._path_to_data_uri(icon)
                    item['icon'] = data_uri or DEFAULT_ICON
                else:
                    # Any other case -> use default placeholder
                    item['icon'] = DEFAULT_ICON
                sanitized.append(item)
            return sanitized
        except Exception as e:
            print(f"Erreur dans getShortcuts: {e}")
            return []

    def getTheme(self):
        return load_theme()

    def saveTheme(self, theme):
        save_theme(theme)
        return True

    def getCustomThemes(self):
        return self.custom_themes

    def saveCustomTheme(self, theme):
        self.custom_themes.append(theme)
        save_custom_themes(self.custom_themes)
        return True

    def pickFile(self):
        try:
            result = webview.windows[0].create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False
            )
            if result:
                file_path = result[0]
                icon = self.get_file_icon(file_path)
                if not icon:
                    icon = DEFAULT_ICON
                return {
                    'path': file_path,
                    'icon': icon
                }
            return None
        except Exception as e:
            print(f"Error in file dialog: {e}")
            return None

    def pickIcon(self):
        try:
            result = webview.windows[0].create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
            )
            if result:
                icon_path = result[0]
                try:
                    with open(icon_path, 'rb') as f:
                        icon_data = base64.b64encode(f.read()).decode()
                        return f"data:image/png;base64,{icon_data}"
                except Exception as e:
                    print(f"Error reading icon file: {e}")
                    return None
            return None
        except Exception as e:
            print(f"Error in file dialog: {e}")
            return None

    def addShortcut(self, data):
        if os.path.exists(data.get("path", "")):
            # Toujours récupérer l'icône par défaut, sauf si une icône personnalisée est fournie
            if not data.get("icon") or data.get("icon") == "(Icône par défaut)":
                data["icon"] = self.get_file_icon(data["path"])
            if not data["icon"]:  # Si l'extraction a échoué
                data["icon"] = DEFAULT_ICON
        # If icon is an HTTP URL (e.g. empty src turned into app origin), convert to default
        if isinstance(data.get("icon"), str) and data.get("icon", "").startswith("http"):
            data["icon"] = DEFAULT_ICON
        self.shortcuts.append(data)
        save_shortcuts(self.shortcuts)
        return self.shortcuts

    def openShortcut(self, path):
        try:
            os.startfile(path)
            return True
        except Exception as e:
            print(f"Error opening file: {e}")
            return False

    def updateShortcut(self, index, data):
        try:
            if index < 0 or index >= len(self.shortcuts):
                return False
            # Mettre à jour l'icône si nécessaire
            if os.path.exists(data.get("path", "")):
                if not data.get("icon") or data.get("icon") == "(Icône par défaut)":
                    data["icon"] = self.get_file_icon(data["path"])
            # Normalize HTTP-looking icon values to default
            if isinstance(data.get("icon"), str) and data.get("icon", "").startswith("http"):
                data["icon"] = DEFAULT_ICON
            self.shortcuts[index] = data
            save_shortcuts(self.shortcuts)
            return True
        except Exception as e:
            print(f"Error updating shortcut: {e}")
            return False

    def deleteShortcut(self, index):
        try:
            if index < 0 or index >= len(self.shortcuts):
                return False
            del self.shortcuts[index]
            save_shortcuts(self.shortcuts)
            return True
        except Exception as e:
            print(f"Error deleting shortcut: {e}")
            return False

if __name__ == '__main__':
    api = Api()

    # Configuration de Bottle pour servir les fichiers statiques
    app = bottle.Bottle()
    
    @app.route('/')
    def home():
        return bottle.static_file('index.html', root='web')

    @app.route('/<filepath:path>')
    def serve_static(filepath):
        return bottle.static_file(filepath, root='web')
    
    # Démarrer le serveur Bottle dans un thread
    server = threading.Thread(target=lambda: bottle.run(app=app, host='127.0.0.1', port=8080, quiet=True))
    server.daemon = True
    server.start()

    # Créer la fenêtre pywebview
    window = webview.create_window(
        'Gestionnaire de raccourcis',
        'http://127.0.0.1:8080',
        js_api=api,
        width=1000,
        height=800,
        min_size=(800, 600)
    )

    # Démarrer en mode debug
    webview.start(debug=True)