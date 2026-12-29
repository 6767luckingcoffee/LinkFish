#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LinkFish / 内网互传  —— 电脑端

双击即用，随程序起一个局域网 HTTP 服务（默认 33950）。
手机装同目录产出的「互传」APK，同一个 WiFi 下自动发现并连接。

* 电脑 → 手机：拖文件到窗口 / 点📎 / 粘贴，或直接打字发送
* 手机 → 电脑：手机端发文字、图片、视频、音频、任意文件、拍照；
               文件自动落在「收件箱」里
* 格式不限：PDF/Office/TXT、图片、视频、音频、压缩包……  按扩展名和 MIME 分类
"""

import os
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time

try:
    import faulthandler
    _FH = open(os.path.join(tempfile.gettempdir(), "LinkFish_crash.log"), "ab")
    faulthandler.enable(file=_FH)
except Exception:
    pass

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QGuiApplication, QImage,
                           QImageReader, QKeySequence, QPainter, QPixmap)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QFileDialog,
                               QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QSpinBox, QTextEdit,
                               QVBoxLayout, QWidget)

import linkfish_jxr
import linkfish_video
import linkfish_core as core

if getattr(sys, "frozen", False):
    # PyInstaller 冻结后：配置/收件箱/发件箱 一律落在 exe 旁边（便携）
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
DATA = HERE
APP_NAME = "内网互传"

C_BG = "#0f1116"
C_BAR = "#151821"
C_LINE = "#232734"
C_TXT = "#e8ebf2"
C_DIM = "#7f879b"
C_ME = "#2a56bd"
C_OTHER = "#1b1f2a"
C_CARD = "#1b1f2a"


# --------------------------------------------------------------------------- #
# 单实例
# --------------------------------------------------------------------------- #
MUTEX_NAME = "Local\\LinkFish_HuChuan_Single_Instance"
_mutex = None            # 必须保持引用，一旦释放互斥量就没了


def instance_guard():
    """抢一把命名互斥量。返回 True = 我是本机唯一的实例。

    已经有了的话，另一处已经开着的窗口会被顶到前面，这里直接退出。
    """
    global _mutex
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL,
                                     wintypes.LPCWSTR]
        ctypes.set_last_error(0)
        h = k32.CreateMutexW(None, False, MUTEX_NAME)
        already = ctypes.get_last_error() == 183      # ERROR_ALREADY_EXISTS
        if h:
            _mutex = h                                # 保持引用，别被回收
        return not already
    except Exception:
        return True                                   # 拿不到锁就照常启动


def raise_existing(timeout=1.5):
    """请已经在跑的那个实例把窗口顶上来。"""
    import urllib.request
    try:
        urllib.request.urlopen(
            "http://127.0.0.1:%d/api/raise" % core.PORT,
            data=b"", timeout=timeout).read(64)
        return True
    except Exception:
        return False


# 整窗只有这一张样式表（以前是每个控件各自 setStyleSheet，
# 每设一次 Qt 都要重新编译一遍规则，几十个控件叠起来白卡 0.3 秒）
APP_QSS = """
QWidget#central,QWidget#flow{background:%(bg)s;}
QFrame#bar{background:%(bar)s;border:0;border-bottom:1px solid %(line)s;}
QFrame#bot{background:%(bar)s;border:0;border-top:1px solid %(line)s;}
QLabel#title{color:%(txt)s;font-size:15px;font-weight:600;}
QLabel#sub{color:%(dim)s;font-size:11.5px;}
QPushButton#hbtn{background:#222736;border:0;border-radius:9px;color:#aab2c5;
  padding:7px 12px;font-size:12px;}
QPushButton#hbtn:hover{background:#2b3244;}
QLabel#addrbar{background:#141926;border-top:0;border-bottom:1px solid #202839;color:#8fb4ff;font-family:Consolas,"Cascadia Mono",monospace;font-size:12px;padding:6px 16px;}
QLabel#addrbar[on="true"]{color:#5fd08a;}
QLabel#addrbar[warn="true"]{color:#e8a33d;background:#1f1a12;}
QLabel#porttag{background:#1b2436;border:1px solid #2c3b58;border-radius:8px;
  color:#8fb4ff;font-size:12px;font-weight:600;padding:6px 9px;}
QScrollArea{background:%(bg)s;border:0;}
QScrollBar:vertical{background:transparent;width:8px;margin:2px;}
QScrollBar::handle:vertical{background:#2b3244;border-radius:4px;min-height:30px;}
QScrollBar::add-line,QScrollBar::sub-line{height:0;}
QScrollBar::add-page,QScrollBar::sub-page{background:transparent;}
QPushButton#bfile{background:#1d2230;border:1px solid #2a3040;border-radius:12px;
  color:#c6cee0;font-size:17px;}
QPushButton#bfile:hover{background:#28304a;}
QTextEdit#input{background:#1d2230;border:1px solid #2a3040;border-radius:12px;
  color:%(txt)s;padding:10px 12px;font-size:14px;}
QTextEdit#input:focus{border-color:#3c5a9e;}
QPushButton#send{background:#4f8bff;border:0;border-radius:12px;color:#fff;
  font-size:14px;font-weight:600;}
QPushButton#send:disabled{background:#31384a;color:#7c8496;}
/* ---- 消息气泡 ---- */
QFrame#mboxMe{background:%(me)s;border:1px solid #3a63c8;border-radius:12px;}
QFrame#mbox{background:%(card)s;border:1px solid #262b3a;border-radius:12px;}
QLabel#bubIco{background:#252b3b;border:0;border-radius:9px;font-size:17px;}
QLabel#bubPic{background:#000;border:0;border-radius:8px;}
QLabel#bubText{color:%(txt)s;font-size:14px;}
QLabel#bubTextMe{color:#ffffff;font-size:14px;}
QLabel#bubName{color:%(txt)s;font-size:13px;font-weight:600;}
QLabel#bubNameMe{color:#ffffff;font-size:13px;font-weight:600;}
QLabel#bubMeta{color:%(dim)s;font-size:11.5px;}
QLabel#bubMetaMe{color:#c6d4f5;font-size:11.5px;}
QPushButton#bubBtnMe{background:#3b62c0;border:0;border-radius:7px;color:#fff;
  padding:5px 11px;font-size:11.5px;}
QPushButton#bubBtnMe:hover{background:#4a72d0;}
QPushButton#bubBtn{background:#283250;border:0;border-radius:7px;color:#cfe0ff;
  padding:5px 11px;font-size:11.5px;}
QPushButton#bubBtn:hover{background:#324068;}
/* ---- 本地转换器：手机离线时在主窗口里露出来 ---- */
QFrame#convwrap{background:#12161f;border-bottom:1px solid #232734;}
QLabel#chead{color:#e8ebf2;font-size:14.5px;font-weight:600;}
QLabel#csub{color:#8b93a7;font-size:11.5px;}
QLabel#cgpu{color:#6a90ff;font-size:11.5px;}
QFrame#ccard{background:#171b26;border:1px solid #232a3a;border-radius:12px;}
QFrame#ccard:hover{background:#1b2130;border:1px solid #2f3c58;}
QLabel#cico{font-size:22px;}
QLabel#ctitle{color:#e8ebf2;font-size:14px;font-weight:600;}
QLabel#cdesc{color:#8b93a7;font-size:11.5px;}
QPushButton#cbtn{background:#4f8bff;color:#fff;border:0;border-radius:8px;
  padding:7px 16px;font-size:12.5px;font-weight:600;}
QPushButton#cbtn:hover{background:#5f97ff;}
/* ---- 顶部后台任务进度横幅 ---- */
QFrame#taskbar{background:#162033;border-bottom:1px solid #263652;}
QLabel#tklabel{color:#dbe6ff;font-size:12px;}
QLabel#tksub{color:#8fb4ff;font-size:11.5px;}
QProgressBar#tkpg{background:#0f1624;border:0;border-radius:3px;max-height:6px;}
QProgressBar#tkpg::chunk{background:#4f8bff;border-radius:3px;}
QPushButton#tkbtn{background:#283250;border:0;border-radius:6px;color:#cfe0ff;
  padding:3px 9px;font-size:11px;}
QPushButton#tkbtn:hover{background:#324068;}
""" % {"bg": C_BG, "bar": C_BAR, "line": C_LINE, "txt": C_TXT, "dim": C_DIM,
       "me": C_ME, "card": C_CARD}


def lan_ip():
    """本机最该给手机用的地址。

    具体探测在 linkfish_core.local_ips()：向系统要真实网卡清单、按能不能连通
    排序，而不是只看默认路由猜一个（装 VPN / 多网口时以前会猜错）。
    """
    try:
        return core.primary_ip() or ""
    except Exception:
        return ""


# 一个局域网地址都探测不到时，地址条上显示这个（绝不显示 127.0.0.1）
NO_ADDR = "未检测到局域网地址 · 请连上 WiFi 或网线（当前仅本机可访问）"
NO_ADDR_TIP = ("手机找不到这台电脑。按顺序确认：\n"
               "1. 这台电脑已经连上 WiFi 或插着网线（不是只有飞行模式/无线没连）\n"
               "2. 路由器的「AP 隔离 / 访客网络」没把手机和电脑隔开\n"
               "3. Windows 防火墙弹窗时点过「允许」\n"
               "4. 手机和电脑在同一个网段（例如都是 192.168.3.x）\n"
               "点右键可以「重新探测本机地址」。")


def _store_of(w):
    """从对话框沿父链找 Store（主窗有 fish.store，设置窗有 store）。"""
    p = w
    while p is not None:
        st = getattr(p, "store", None)
        if st is None:
            fish = getattr(p, "fish", None)
            st = getattr(fish, "store", None) if fish is not None else None
        if st is not None:
            return st
        try:
            p = p.parent()
        except Exception:
            break
    return None


def human(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return ("%d %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0


def cat_icon(cat):
    return {"image": "🖼", "video": "🎬", "audio": "🎵",
            "doc": "📄", "file": "📦"}.get(cat, "📦")


def thumb_qimage(path, max_w=300, store=None):
    """在后台线程里读缩略图并返回 QImage（QImage 可跨线程，QPixmap 只能在主线程建）。"""
    try:
        if linkfish_jxr.is_jxr(path):
            def _dec(ev):
                return linkfish_jxr.to_png_cached(
                    path, max(max_w, 360), cancel_event=ev)
            if store is not None:
                data = store.track_io_decode(
                    "jxr", "解码 HDR 图片预览", os.path.basename(path), _dec)
            else:
                data = _dec(None)
            img = QImage.fromData(data, "PNG")
            if img.isNull():
                return None
            if img.width() > max_w:
                img = img.scaledToWidth(max_w, Qt.SmoothTransformation)
            return img
    except Exception:
        return None
    try:
        r = QImageReader(path)
        r.setAutoTransform(True)
        sz = r.size()
        if sz.isValid() and sz.width() > max_w:
            r.setScaledSize(QSize(max_w, int(sz.height() * max_w / max(sz.width(), 1))))
        img = r.read()
        if img.isNull():
            return None
        return img
    except Exception:
        return None


def thumb(path, max_w=300):
    img = thumb_qimage(path, max_w)
    return QPixmap.fromImage(img) if img is not None else None


# 缩略图缓存与并发去重：同一张图只解码一次，结果由 Qt 信号排队送回主线程。
_THUMB_CACHE = {}
_THUMB_INFLIGHT = {}
_THUMB_LOCK = threading.Lock()


def request_thumb(path, max_w, cb):
    try:
        mt = os.path.getmtime(path)
    except Exception:
        mt = 0
    key = (path, mt, int(max_w))
    with _THUMB_LOCK:
        if key in _THUMB_CACHE:
            cb(_THUMB_CACHE[key])
            return
        if key in _THUMB_INFLIGHT:
            _THUMB_INFLIGHT[key].append(cb)
            return
        _THUMB_INFLIGHT[key] = [cb]

    def work():
        try:
            st = _thumb_store
            img = thumb_qimage(path, max_w, store=st)
        except Exception:
            img = None
        with _THUMB_LOCK:
            cbs = _THUMB_INFLIGHT.pop(key, [])
            if img is not None:
                if len(_THUMB_CACHE) > 120:
                    _THUMB_CACHE.clear()
                _THUMB_CACHE[key] = img
        for f in cbs:
            try:
                f(img)
            except Exception:
                pass

    threading.Thread(target=work, name="lf-thumb", daemon=True).start()


_thumb_store = None


# --------------------------------------------------------------------------- #
# 输入框：Enter 发送 / Shift+Enter 换行
# --------------------------------------------------------------------------- #
class Input(QTextEdit):
    send = Signal()

    def __init__(self):
        QTextEdit.__init__(self)
        self.setPlaceholderText("输入文字，Enter 发送，Shift+Enter 换行；也可以把文件拖进窗口")
        self.setAcceptRichText(False)
        self.setFixedHeight(44)
        self.setObjectName("input")
        self.textChanged.connect(self._grow)

    def _grow(self):
        h = int(self.document().size().height()) + 24
        self.setFixedHeight(max(44, min(120, h)))

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and \
                not (ev.modifiers() & Qt.ShiftModifier):
            self.send.emit()
            return
        QTextEdit.keyPressEvent(self, ev)


# --------------------------------------------------------------------------- #
# 消息控件
# --------------------------------------------------------------------------- #
class Bubble(QFrame):
    """一条消息（文字气泡或文件卡片），自己/对方左右对齐。"""

    pic_ready = Signal(object)          # 后台解码完 → 排队回主线程设置图片

    def __init__(self, item, mine, on_open=None, store=None):
        QFrame.__init__(self)
        self.item = item
        self.pic_ready.connect(self._set_pic, Qt.QueuedConnection)
        self.mine = mine
        self.store = store
        kind = item.get("kind")
        cat = item.get("cat") or ""
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("mboxMe" if mine else "mbox")
        box.setMaximumWidth(400)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(12, 9, 12, 10)
        bl.setSpacing(6)

        if kind == "text":
            lab = QLabel(item.get("text", ""))
            lab.setWordWrap(True)
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lab.setObjectName("bubTextMe" if mine else "bubText")
            bl.addWidget(lab)
        else:
            head = QHBoxLayout()
            head.setSpacing(9)
            ic = QLabel(cat_icon(cat))
            ic.setFixedSize(34, 34)
            ic.setAlignment(Qt.AlignCenter)
            ic.setObjectName("bubIco")
            head.addWidget(ic)

            col = QVBoxLayout()
            col.setSpacing(1)
            nm = QLabel(item.get("name") or "文件")
            nm.setWordWrap(True)
            nm.setObjectName("bubNameMe" if mine else "bubName")
            meta = QLabel(human(item.get("size")))
            meta.setObjectName("bubMetaMe" if mine else "bubMeta")
            col.addWidget(nm)
            col.addWidget(meta)
            head.addLayout(col, 1)
            bl.addLayout(head)

            path = item.get("path") or ""
            pending = bool(item.get("pending"))
            if pending:
                hm = item.get("hmode") or "size"
                if hm == "mem":
                    tip = QLabel("⏳ 在内存里（不落盘），点「另存」写进收件箱")
                elif hm == "disk":
                    tip = QLabel("⏳ 正在直接写进收件箱")
                else:
                    tip = QLabel("⏳ 在内存里，超过上限的文件会直接落盘")
                tip.setWordWrap(True)
                tip.setObjectName("bubMetaMe" if mine else "bubMeta")
                bl.addWidget(tip)
                b_sv = QPushButton("存进收件箱")
                b_sv.setCursor(Qt.PointingHandCursor)
                b_sv.setObjectName("bubBtnMe" if mine else "bubBtn")
                b_sv.setToolTip("把这条从内存写进收件箱")
                b_sv.clicked.connect(lambda _=False, i=item.get("id"): self._save_one(i))
                bl.addWidget(b_sv, 0, Qt.AlignLeft)
            if cat == "image" and path and os.path.isfile(path):
                self.pic = QLabel("预览加载中…" if linkfish_jxr.is_jxr(path) else "")
                self.pic.setAlignment(Qt.AlignCenter)
                self.pic.setMinimumHeight(80)
                self.pic.setObjectName("bubPic")
                self.pic.setScaledContents(False)
                bl.addWidget(self.pic)
                self.pic.setVisible(not linkfish_jxr.is_jxr(path))
                request_thumb(path, 360, self.pic_ready.emit)
            elif cat in ("video", "audio") and path:
                tag = "🎬 视频" if cat == "video" else "🎵 音频"
                t = QLabel("%s · 点「播放」用系统播放器打开" % tag)
                t.setWordWrap(True)
                t.setObjectName("bubMetaMe" if mine else "bubMeta")
                bl.addWidget(t)
                if cat == "video":
                    self.hv = QLabel(self._vsum_text(item))
                    self.hv.setWordWrap(True)
                    self.hv.setObjectName("bubMetaMe" if mine else "bubMeta")
                    bl.addWidget(self.hv)

            if path and not pending:
                acts = QHBoxLayout()
                acts.setSpacing(6)
                if mine:
                    for text, fn in (("打开", lambda: self._open(path)),
                                     ("文件夹", lambda: self._reveal(path))):
                        b = QPushButton(text)
                        b.setCursor(Qt.PointingHandCursor)
                        b.setObjectName("bubBtnMe")
                        b.clicked.connect(fn)
                        acts.addWidget(b)
                else:
                    for text, fn in (("打开", lambda: self._open(path)),
                                     ("文件夹", lambda: self._reveal(path))):
                        b = QPushButton(text)
                        b.setCursor(Qt.PointingHandCursor)
                        b.setObjectName("bubBtn")
                        b.clicked.connect(fn)
                        acts.addWidget(b)
                    t2 = QLabel("已存入收件箱")
                    t2.setObjectName("bubMeta")
                    acts.addWidget(t2)
                if cat == "video" and path:
                    self.bv = QPushButton("转 SDR")
                    self.bv.setCursor(Qt.PointingHandCursor)
                    self.bv.setObjectName("bubBtnMe" if mine else "bubBtn")
                    self.bv.setToolTip("后台转成 SDR（上方会显示实时进度，可随时取消）")
                    self.bv.clicked.connect(lambda: self._to_sdr(path))
                    acts.addWidget(self.bv)
                acts.addStretch(1)
                bl.addLayout(acts)

        if mine:
            outer.addStretch(1)
        outer.addWidget(box)
        if not mine:
            outer.addStretch(1)

    def _set_pic(self, img):
        """主线程槽：把后台算好的 QImage 贴到 QLabel 上。"""
        try:
            if img is None or not isinstance(img, QImage) or img.isNull():
                self.pic.setVisible(False)
                return
            pm = QPixmap.fromImage(img)
            self.pic.setMinimumHeight(0)
            self.pic.setText("")
            self.pic.setPixmap(pm)
            self.pic.setVisible(True)
        except RuntimeError:
            pass                        # 气泡已被替换/删除，忽略过期回调

    @staticmethod
    def _vsum_text(item):
        if item.get("vhdr"):
            return "HDR 视频（%s）：转 SDR 后普通屏幕才不发黑发灰" % (item.get("vhdr_kind") or "HDR")
        if item.get("vsum"):
            return "%s" % item.get("vsum")
        return "正在读取视频编码信息…"

    def set_video_info(self, vsum, vhdr, kind=""):
        try:
            self.item["vsum"] = vsum
            self.item["vhdr"] = vhdr
            self.item["vhdr_kind"] = kind
            if hasattr(self, "hv"):
                self.hv.setText(self._vsum_text(self.item))
        except RuntimeError:
            pass

    def _to_sdr(self, path):
        """点「转 SDR」：交给 Store 后台任务，立刻返回，进度在窗口上方横幅。"""
        if not self.store:
            QMessageBox.warning(self, "转不了", "服务还没准备好，请稍后再试。")
            return
        if not linkfish_video.ready():
            QMessageBox.warning(self, "转不了", "找不到 ffmpeg，转码功能不可用。")
            return
        iid = self.item.get("id")
        ok, msg = self.store.transcode(iid, "sdr")
        try:
            self.bv.setText("转码中（见上方进度）" if ok else "已在转码")
            self.bv.setEnabled(False)
            QTimer.singleShot(4000, self._reset_bv)
        except RuntimeError:
            pass
        if not ok and "已经在转" not in msg:
            QMessageBox.information(self, "转 SDR", msg)

    def _reset_bv(self):
        try:
            self.bv.setText("转 SDR")
            self.bv.setEnabled(True)
        except RuntimeError:
            pass

    def _save_one(self, iid):
        if not self.store:
            return
        if not self.store.flush_one(iid):
            QMessageBox.warning(self, "存不进去", "这个文件现在写不进收件箱。")

    def _open(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _reveal(self, path):
        try:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


# --------------------------------------------------------------------------- #
# 主窗口
# --------------------------------------------------------------------------- #
class SettingsDialog(QDialog):
    """内存暂存相关的几个数值，改完立刻生效并写进 配置.json。"""

    def __init__(self, store, fish=None, parent=None):
        QDialog.__init__(self, parent)
        self.store = store
        self.fish = fish
        self.port_result = None       # 端口改了就把新端口带回去，外面重启服务
        self.setWindowTitle("设置")
        self.setMinimumWidth(400)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(12)

        t = QLabel("收到文件后先放在内存里，等你点了才写进收件箱。"
                   "下面两个按钮可以强制全部留内存、或者全部直接落盘。")
        t.setWordWrap(True)
        v.addWidget(t)

        mode = str(getattr(store, "hold_mode", "size") or "size")
        row_b = QHBoxLayout()
        self.b_mem = QPushButton("全部留在内存（不落盘）")
        self.b_mem.setCheckable(True)
        self.b_mem.setCursor(Qt.PointingHandCursor)
        self.b_mem.setToolTip("无论文件多大，都只放内存，绝不写进磁盘。\n"
                             "关闭程序时这些文件会丢，界面右下角有提示。")
        self.b_mem.setChecked(mode == "mem")
        row_b.addWidget(self.b_mem)
        self.b_disk = QPushButton("全部直接落盘（不进内存）")
        self.b_disk.setCheckable(True)
        self.b_disk.setCursor(Qt.PointingHandCursor)
        self.b_disk.setToolTip("无论文件多大，收到就直接写进收件箱，内存里一点不留。")
        self.b_disk.setChecked(mode == "disk")
        row_b.addWidget(self.b_disk)
        v.addLayout(row_b)
        self.b_mem.toggled.connect(self._on_mem)
        self.b_disk.toggled.connect(self._on_disk)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("单文件暂存上限"))
        self.sp_mb = QSpinBox()
        self.sp_mb.setRange(1, 65536)
        self.sp_mb.setSuffix(" MB")
        self.sp_mb.setValue(int(round(store.hold_max_mb)))
        self.sp_mb.setToolTip("两个按钮都不按时生效：不超过这个大小的留内存，"
                             "超过的直接落盘。")
        row2.addWidget(self.sp_mb, 1)
        v.addLayout(row2)

        h = QLabel("两个按钮都不按 = 按上面的上限走：小的留内存，大的直接落盘。"
                   "内存里的文件不会自己落盘，要手动存。")
        self.lab_hint = h
        h.setWordWrap(True)
        v.addWidget(h)

        v.addSpacing(6)
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("服务端口"))
        self.sp_port = QSpinBox()
        self.sp_port.setRange(1024, 65535)
        self.sp_port.setValue(int(getattr(store, "port", 33950)))
        self.sp_port.setToolTip("手机要连的就是这个端口。改完会自动重启服务，"
                                "之后手机上的地址也要跟着改。")
        row3.addWidget(self.sp_port, 1)
        v.addLayout(row3)

        ptip = QLabel("改端口后服务会重连一次，手机端右上角设置里把端口改成一样的。")
        ptip.setWordWrap(True)
        ptip.setObjectName("sub")
        v.addWidget(ptip)

        v.addSpacing(10)
        row_g = QHBoxLayout()
        row_g.addWidget(QLabel("GPU 加速"))
        self.cb_gpu = QCheckBox("允许显卡硬解 + 硬编（CUDA / NVENC / QSV）")
        self.cb_gpu.setChecked(str(getattr(store, "gpu_mode", "off")) == "auto")
        self.cb_gpu.setToolTip(
            "打开后：视频解码优先走显卡硬解（NVIDIA CUDA/NVDEC、Intel QSV、AMD/通用 D3D11VA），\n"
            "编码优先走硬件编码器（NVENC / QSV / AMF），大幅降低 CPU 占用。\n"
            "HDR 色调映射仍由 CPU 完成（已按低优先级运行，避免拖卡系统），\n"
            "显卡不支持某格式时会自动回退 CPU，不会报错。")
        row_g.addWidget(self.cb_gpu, 1)
        v.addLayout(row_g)

        self.lab_gpu = QLabel("")
        self.lab_gpu.setWordWrap(True)
        self.lab_gpu.setObjectName("sub")
        v.addWidget(self.lab_gpu)
        self._sub_dlg = None

        v.addSpacing(6)
        row_j = QHBoxLayout()
        row_j.addWidget(QLabel("HDR 工具"))
        b_j = QPushButton("JXR 转 PNG…")
        b_j.setCursor(Qt.PointingHandCursor)
        b_j.setToolTip("把 .jxr / .wdp / .hdp / .hdr 转成 PNG")
        b_j.clicked.connect(lambda: self._open_tool(JxrDialog))
        row_j.addWidget(b_j)
        b_v = QPushButton("视频转码…")
        b_v.setCursor(Qt.PointingHandCursor)
        b_v.setToolTip("HDR 视频转 SDR（治发黑发灰）、修元数据、转 HDR10")
        b_v.clicked.connect(lambda: self._open_tool(VideoDialog))
        row_j.addWidget(b_v)
        row_j.addStretch(1)
        v.addLayout(row_j)


        row_now = QHBoxLayout()
        self.now = QLabel("")
        row_now.addWidget(self.now, 1)
        self.b_flush = QPushButton("立即全部存进收件箱")
        self.b_flush.setCursor(Qt.PointingHandCursor)
        self.b_flush.setToolTip("把内存里暂存的文件全部写进收件箱")
        self.b_flush.clicked.connect(self._flush_now)
        row_now.addWidget(self.b_flush)
        v.addLayout(row_now)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._refresh_now)
        self._tick.start(1000)
        self._refresh_now()

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_ok = QPushButton("保存")
        b_ok.setDefault(True)
        b_ok.clicked.connect(self._save)
        b_no = QPushButton("取消")
        b_no.clicked.connect(self.reject)
        btns.addWidget(b_no)
        btns.addWidget(b_ok)
        v.addLayout(btns)

    def _on_mem(self, on):
        if on and self.b_disk.isChecked():
            self.b_disk.setChecked(False)
        self._sync_hint()

    def _on_disk(self, on):
        if on and self.b_mem.isChecked():
            self.b_mem.setChecked(False)
        self._sync_hint()

    def _sync_hint(self):
        try:
            if self.b_mem.isChecked():
                self.lab_hint.setText("内存里的文件不会自动落盘；关程序就没了，"
                                      "请用下面的「立即全部存进收件箱」。")
            elif self.b_disk.isChecked():
                self.lab_hint.setText("所有文件一收到就直接写进收件箱，内存里不留。")
            else:
                self.lab_hint.setText("两个按钮都不按 = 按上面的上限走：小的留内存，"
                                      "大的直接落盘。内存里的文件不会自己落盘，要手动存。")
            self.sp_mb.setEnabled(not (self.b_mem.isChecked() or self.b_disk.isChecked()))
        except Exception:
            pass

    def _open_tool(self, cls):
        """非模态打开工具窗并持强引用，转码时还能看见主窗口上方的任务进度。"""
        try:
            if self._sub_dlg is not None and isinstance(self._sub_dlg, cls) \
                    and self._sub_dlg.isVisible():
                self._sub_dlg.raise_()
                self._sub_dlg.activateWindow()
                return
        except RuntimeError:
            pass
        self._sub_dlg = cls(self)
        self._sub_dlg.setWindowModality(Qt.NonModal)
        self._sub_dlg.show()
        self._sub_dlg.raise_()
        self._sub_dlg.activateWindow()

    def _refresh_now(self):
        try:
            st = self.store.settings()
        except Exception:
            return
        n = sum(1 for it in self.store.items if it.get("pending"))
        self.now.setText("当前内存里暂存 %d 个文件，共 %.1f MB" % (n, st.get("held_mb", 0)))
        try:
            self._sync_hint()
        except Exception:
            pass
        try:
            on = self.cb_gpu.isChecked()
            tip = self.store._gpu_label() if on else "CPU 编码（libx264 / libx265）"
            dec = linkfish_video.decode_label()
            if not on:
                dec = "CPU 软解（GPU 加速已关闭）"
            self.lab_gpu.setText("现在的编码方式：%s\n现在的解码方式：%s" % (tip, dec))
        except Exception:
            pass

    def _flush_now(self):
        try:
            k = self.store.flush_all()
        except Exception:
            k = 0
        self._refresh_now()
        QMessageBox.information(self, "已存入", "已把 %d 个文件写进收件箱。" % k)

    def _save(self):
        old_port = int(getattr(self.store, "port", 33950))
        mode = "mem" if self.b_mem.isChecked() else (
            "disk" if self.b_disk.isChecked() else "size")
        r = self.store.set_settings({"hold_mode": mode,
                                     "hold_max_mb": self.sp_mb.value(),
                                     "port": self.sp_port.value(),
                                     "gpu_mode": "auto" if self.cb_gpu.isChecked() else "off"})
        if self.sp_port.value() != old_port:
            self.port_result = self.sp_port.value()
        self.accept()


class JxrDialog(QDialog):
    """JXR / HDR → PNG 转换工具（电脑端）。"""

    def __init__(self, parent=None):
        QDialog.__init__(self, parent)
        self.files = []
        self.setWindowTitle("JXR 转 PNG")
        self.setMinimumWidth(520)
        self.setAcceptDrops(True)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)

        tip = QLabel("把 .jxr / .wdp / .hdp / .hdr（HDR 截图）转成到处都能看的 PNG。"
                     "默认保持原尺寸，也可以先缩到指定长边。"
                     "把文件直接拖进这个窗口也行。")
        tip.setWordWrap(True)
        v.addWidget(tip)

        r1 = QHBoxLayout()
        b_pick = QPushButton("选择图片…")
        b_pick.clicked.connect(self._pick)
        r1.addWidget(b_pick)
        self.lab_files = QLabel("还没选文件")
        self.lab_files.setObjectName("sub")
        r1.addWidget(self.lab_files, 1)
        v.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("输出长边上限"))
        self.sp_edge = QSpinBox()
        self.sp_edge.setRange(0, 8192)
        self.sp_edge.setValue(0)
        self.sp_edge.setSpecialValueText("0 = 原尺寸")
        self.sp_edge.setSuffix(" px")
        _st = _store_of(self)
        if _st:
            try:
                self.sp_edge.setValue(int(_st.get_opt("png_edge", 0) or 0))
            except Exception:
                pass
        r2.addWidget(self.sp_edge, 1)
        v.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("输出目录"))
        self.ed_out = QLineEdit()
        _st = _store_of(self)
        self.ed_out.setText(_st.get_dir("png_out", default_png_dir())
                            if _st else default_png_dir())
        r3.addWidget(self.ed_out, 1)
        b_out = QPushButton("浏览…")
        b_out.clicked.connect(self._pick_dir)
        r3.addWidget(b_out)
        v.addLayout(r3)

        self.pg = QProgressBar()
        self.pg.setRange(0, 100)
        self.pg.setValue(0)
        self.pg.setTextVisible(True)
        v.addWidget(self.pg)

        self.lab_st = QLabel("")
        self.lab_st.setObjectName("sub")
        self.lab_st.setWordWrap(True)
        v.addWidget(self.lab_st)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.b_cancel = QPushButton("取消")
        self.b_cancel.setEnabled(False)
        self.b_cancel.clicked.connect(self._cancel_work)
        self.b_go = QPushButton("开始转换")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(self._run)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(self._request_close)
        btns.addWidget(b_close)
        btns.addWidget(self.b_cancel)
        btns.addWidget(self.b_go)
        v.addLayout(btns)
        self._q = queue.Queue()
        self._cancel_ev = threading.Event()
        self._worker = None
        self._close_after = False
        self._poll = QTimer(self)
        self._poll.timeout.connect(self._drain_work)
        self._poll.start(150)

    def _pick(self):
        _st = _store_of(self)
        start = _st.get_dir("png_in", "") if _st else ""
        fs, _ = QFileDialog.getOpenFileNames(
            self, "选择 HDR 图片", start,
            "HDR 图片 (*.jxr *.wdp *.hdp *.hdr);;所有文件 (*.*)")
        if not fs:
            return
        self._set_files(fs)

    def _set_files(self, fs):
        self.files = [f for f in fs if os.path.isfile(f)]
        if not self.files:
            return
        names = "、".join(os.path.basename(f) for f in self.files[:3])
        more = "" if len(self.files) <= 3 else " 等 %d 个" % len(self.files)
        self.lab_files.setText(names + more)
        self.lab_st.setText("")
        self.pg.setValue(0)
        _st = _store_of(self)
        if _st:
            _st.set_dir("png_in", os.path.dirname(self.files[0]))

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dropEvent(self, ev):
        md = ev.mimeData()
        if not md.hasUrls():
            return
        paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        fs = [p for p in paths if linkfish_jxr.is_jxr(p)]
        if fs:
            self._set_files(fs)
            ev.acceptProposedAction()
        else:
            self.lab_st.setText("只认 .jxr / .wdp / .hdp / .hdr 文件")

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选输出目录", self.ed_out.text())
        if d:
            self.ed_out.setText(d)
            _st = _store_of(self)
            if _st:
                _st.set_dir("png_out", d)

    def _run(self):
        if self._worker is not None and self._worker.is_alive():
            return
        if not self.files:
            self.lab_st.setText("先选几张图。")
            return
        out = (self.ed_out.text() or "").strip() or default_png_dir()
        _st = _store_of(self)
        if _st:
            _st.set_dir("png_out", out)
        try:
            os.makedirs(out, exist_ok=True)
        except Exception as e:
            self.lab_st.setText("输出目录建不了：%s" % e)
            return
        edge = self.sp_edge.value()
        if _st:
            _st.set_opt("png_edge", int(edge))
        files = list(self.files)
        self._cancel_ev = threading.Event()
        ev = self._cancel_ev
        self.b_go.setEnabled(False)
        self.b_cancel.setEnabled(True)
        self.pg.setValue(0)

        def work():
            ok = fail = 0
            errs = []
            cancelled = False
            for i, f in enumerate(files, 1):
                if ev.is_set():
                    cancelled = True
                    break
                self._q.put(("prog", int((i - 1) * 100 / max(1, len(files))),
                             "正在转 %d/%d：%s" % (i, len(files), os.path.basename(f))))
                base = os.path.splitext(os.path.basename(f))[0] + ".png"
                dst = os.path.join(out, base)
                n = 1
                while os.path.exists(dst):     # 不覆盖已有文件
                    dst = os.path.join(out, "%s_%d.png" % (base[:-4], n))
                    n += 1
                try:
                    _, _sz = linkfish_jxr.to_png_file(f, dst, edge, cancel_event=ev)
                    ok += 1
                except Exception as e:
                    if ev.is_set() or "已取消" in str(e):
                        cancelled = True
                        break
                    fail += 1
                    errs.append("%s：%s" % (os.path.basename(f), str(e)[:120]))
            self._q.put(("done", ok, fail, errs, cancelled, out))

        self._worker = threading.Thread(target=work, name="lf-jxr-ui", daemon=True)
        self._worker.start()

    def _cancel_work(self):
        self._cancel_ev.set()
        self.lab_st.setText("正在取消…")

    def _drain_work(self):
        try:
            while True:
                m = self._q.get_nowait()
                if m[0] == "prog":
                    self.pg.setValue(m[1])
                    self.lab_st.setText(m[2])
                else:
                    _, ok, fail, errs, cancelled, out = m
                    self.b_go.setEnabled(True)
                    self.b_cancel.setEnabled(False)
                    if cancelled:
                        self.lab_st.setText("已取消（已完成 %d 张）" % ok)
                    else:
                        msg = "转好了 %d 张 → %s" % (ok, out)
                        if fail:
                            msg += "；%d 张失败（%s）" % (fail, "；".join(errs[:2]))
                        self.lab_st.setText(msg)
                        self.pg.setValue(100)
                        if ok and not self._close_after:
                            QDesktopServices.openUrl(QUrl.fromLocalFile(out))
                    if self._close_after:
                        self._close_after = False
                        self.accept()
        except queue.Empty:
            pass

    def _request_close(self):
        """正在解码时点关闭：立刻隐藏窗口，子线程收尾后再销毁 C++ 控件。"""
        if self._worker is not None and self._worker.is_alive():
            self._close_after = True
            self._cancel_ev.set()
            self.hide()
        else:
            self.accept()

    def reject(self):
        self._request_close()

    def closeEvent(self, ev):
        if self._worker is not None and self._worker.is_alive():
            self._close_after = True
            self._cancel_ev.set()
            ev.ignore()
            self.hide()
        else:
            ev.accept()


class VideoDialog(QDialog):
    """HDR 视频转码工具（电脑端）。

    三种模式对应两类毛病：
      · 发黑发灰   → 转 SDR（真色调映射，zscale+tonemap）
      · 元数据错   → 只修元数据（不重编码，秒完成）
      · 想留 HDR   → 转 HDR10（补齐 mastering display / max-cll）
    """

    sig_prog = Signal(int, str)      # 工作线程 → 主线程（进度、状态文字）
    sig_open = Signal(str)           # 转完自动打开输出目录
    sig_gpu = Signal(str)            # 后台探测完编码器 → 主线程更新标签

    def __init__(self, parent=None):
        QDialog.__init__(self, parent)
        self.files = []
        self.info = {}
        self.worker = None
        self._cancel = False
        self._cancel_ev = threading.Event()
        self._close_after = False
        self._closed = False
        self.setWindowTitle("HDR 视频转码")
        self.setMinimumWidth(560)
        self.setAcceptDrops(True)
        self.sig_prog.connect(self._apply_prog, Qt.QueuedConnection)
        self.sig_open.connect(self._open_out, Qt.QueuedConnection)
        self.sig_gpu.connect(self._apply_gpu, Qt.QueuedConnection)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(9)

        tip = QLabel("HDR 视频（BT.2020 + PQ/HLG）在普通播放器、网页里会被当成 SDR 解释，"
                     "于是发黑发灰。转成 SDR 就正常了。把视频直接拖进这个窗口也行。")
        tip.setWordWrap(True)
        v.addWidget(tip)

        self.lab_gpu = QLabel("加速：检测中…")
        self.lab_gpu.setObjectName("sub")
        v.addWidget(self.lab_gpu)
        # 探测硬件编码器要跑一次 ffmpeg（几百毫秒），别卡在 UI 线程里
        QTimer.singleShot(150, self._refresh_gpu)

        r0 = QHBoxLayout()
        b_pick = QPushButton("选择视频…")
        # 注意：这里连着的是 VideoDialog 自己的 _pick，别和 JxrDialog 的搞混
        b_pick.clicked.connect(self._pick)
        r0.addWidget(b_pick)
        self.lab_files = QLabel("还没选视频")
        self.lab_files.setObjectName("sub")
        r0.addWidget(self.lab_files, 1)
        v.addLayout(r0)

        self.lab_probe = QLabel("")
        self.lab_probe.setWordWrap(True)
        self.lab_probe.setObjectName("sub")
        v.addWidget(self.lab_probe)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("处理方式"))
        self.cb_mode = QComboBox()
        self.cb_mode.addItem("转 SDR（治发黑发灰，推荐）", "sdr")
        self.cb_mode.addItem("只修元数据（不重编码，最快）", "retag")
        self.cb_mode.addItem("转 HDR10（保留 HDR，补齐元数据）", "hdr")
        r1.addWidget(self.cb_mode, 1)
        v.addLayout(r1)
        _st0 = _store_of(self)
        if _st0:
            _m = str(_st0.get_opt("video_mode", "sdr") or "sdr")
            for _i in range(self.cb_mode.count()):
                if self.cb_mode.itemData(_i) == _m:
                    self.cb_mode.setCurrentIndex(_i)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("画质"))
        self.cb_q = QComboBox()
        self.cb_q.addItem("快速（小、快）", "fast")
        self.cb_q.addItem("均衡（推荐）", "balanced")
        self.cb_q.addItem("高质量（慢、大）", "high")
        self.cb_q.setCurrentIndex(1)
        r2.addWidget(self.cb_q, 1)
        r2.addSpacing(12)
        r2.addWidget(QLabel("分辨率上限"))
        self.cb_h = QComboBox()
        for label, val in (("原尺寸", 0), ("1080p", 1080), ("720p", 720),
                           ("480p", 480)):
            self.cb_h.addItem(label, val)
        r2.addWidget(self.cb_h, 1)
        v.addLayout(r2)
        if _st0:
            _q = str(_st0.get_opt("video_q", "balanced") or "balanced")
            for _i in range(self.cb_q.count()):
                if self.cb_q.itemData(_i) == _q:
                    self.cb_q.setCurrentIndex(_i)
            try:
                _h = int(_st0.get_opt("video_h", 0) or 0)
                for _i in range(self.cb_h.count()):
                    if int(self.cb_h.itemData(_i) or 0) == _h:
                        self.cb_h.setCurrentIndex(_i)
            except Exception:
                pass

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("输出目录"))
        self.ed_out = QLineEdit()
        _st = _store_of(self)
        self.ed_out.setText(_st.get_dir("video_out", linkfish_video.default_out_dir(HERE))
                            if _st else linkfish_video.default_out_dir(HERE))
        r3.addWidget(self.ed_out, 1)
        b_out = QPushButton("浏览…")
        b_out.clicked.connect(self._pick_dir)
        r3.addWidget(b_out)
        v.addLayout(r3)

        self.pg = QProgressBar()
        self.pg.setRange(0, 100)
        self.pg.setValue(0)
        self.pg.setTextVisible(True)
        v.addWidget(self.pg)

        self.lab_st = QLabel("")
        self.lab_st.setObjectName("sub")
        self.lab_st.setWordWrap(True)
        v.addWidget(self.lab_st)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.b_cancel = QPushButton("取消转码")
        self.b_cancel.setEnabled(False)
        self.b_cancel.clicked.connect(self._cancel_work)
        self.b_go = QPushButton("开始转码")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(self._run)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(self._request_close)
        btns.addWidget(b_close)
        btns.addWidget(self.b_cancel)
        btns.addWidget(self.b_go)
        v.addLayout(btns)

        if not linkfish_video.ready():
            self.lab_st.setText("找不到 ffmpeg：把 ffmpeg.exe 放到 tools\\ffmpeg\\bin 下面。")
        elif not linkfish_video.has_zscale():
            self.lab_st.setText("当前 ffmpeg 没带 zscale，色调映射会退化（能看但不完美）。"
                                "换成 tools\\ffmpeg 下的完整版即可。")

    def _refresh_gpu(self):
        """后台探测编码器 + 显示当前解码方式，绝不阻塞主线程。"""
        dec = linkfish_video.decode_label()

        def work():
            try:
                g = linkfish_video.gpu_info() or {}
            except Exception:
                g = {}
            lab = g.get("label") or ""
            if lab:
                txt = ("编码：%s\n解码：%s（HDR 色调映射由 CPU 低优先级完成）"
                       % (lab, dec))
            else:
                txt = ("编码：CPU（libx264 / libx265）。到「设置」勾选 GPU 加速可用显卡硬编。\n"
                       "解码：" + dec)
            try:
                self.sig_gpu.emit(txt)
            except Exception:
                pass

        threading.Thread(target=work, name="lf-vgpu", daemon=True).start()

    def _apply_gpu(self, txt):
        if self._closed:
            return
        try:
            self.lab_gpu.setText(txt)
        except RuntimeError:
            pass

    def _pick(self):
        _st = _store_of(self)
        start = _st.get_dir("video_in", "") if _st else ""
        fs, _ = QFileDialog.getOpenFileNames(
            self, "选择视频", start,
            "视频 (*.mp4 *.mov *.mkv *.avi *.wmv *.flv *.webm *.m4v *.ts *.m2ts "
            "*.3gp *.mpg *.mpeg);;所有文件 (*.*)")
        if not fs:
            return
        self._set_files(fs)

    def _set_files(self, fs):
        self.files = [f for f in fs if os.path.isfile(f)]
        if not self.files:
            return
        names = "、".join(os.path.basename(f) for f in self.files[:3])
        more = "" if len(self.files) <= 3 else " 等 %d 个" % len(self.files)
        self.lab_files.setText(names + more)
        self.info = {}
        self.pg.setValue(0)
        _st = _store_of(self)
        if _st:
            _st.set_dir("video_in", os.path.dirname(self.files[0]))
        if self.files:
            QApplication.setOverrideCursor(Qt.BusyCursor)
            try:
                i = linkfish_video.probe(self.files[0])
            finally:
                QApplication.restoreOverrideCursor()
            self.info[self.files[0]] = i
            if i:
                self.lab_probe.setText("首个：%s" % linkfish_video.summary(i))
                if not i.get("hdr"):
                    self.lab_probe.setText(
                        "首个：%s（看起来不是 HDR，转 SDR 意义不大）"
                        % linkfish_video.summary(i))
            else:
                self.lab_probe.setText("首个：读不到视频信息（可能不是视频文件）")

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选输出目录", self.ed_out.text())
        if d:
            self.ed_out.setText(d)
            _st = _store_of(self)
            if _st:
                _st.set_dir("video_out", d)

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dropEvent(self, ev):
        md = ev.mimeData()
        if not md.hasUrls():
            return
        paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        fs = [p for p in paths if os.path.isfile(p)]
        if fs:
            self._set_files(fs)
            ev.acceptProposedAction()

    def _run(self):
        if not self.files:
            self.lab_st.setText("先选视频。")
            return
        if self.worker is not None and self.worker.is_alive():
            return
        out = (self.ed_out.text() or "").strip() or linkfish_video.default_out_dir(HERE)
        _st = _store_of(self)
        if _st:
            _st.set_dir("video_out", out)
        try:
            os.makedirs(out, exist_ok=True)
        except Exception as e:
            self.lab_st.setText("输出目录建不了：%s" % e)
            return
        mode = self.cb_mode.currentData()
        q = self.cb_q.currentData()
        h = int(self.cb_h.currentData() or 0)
        if _st:
            _st.set_opt("video_mode", mode)
            _st.set_opt("video_q", q)
            _st.set_opt("video_h", h)
        self.b_go.setEnabled(False)
        self.b_cancel.setEnabled(True)
        self.pg.setValue(0)
        self._cancel_ev = threading.Event()
        self._cancel = False
        self._close_after = False
        self.worker = threading.Thread(
            target=self._work,
            args=(list(self.files), out, mode, q, h, self._cancel_ev),
            daemon=True)
        self.worker.start()
        self._poll = QTimer(self)
        self._poll.timeout.connect(self._tick)
        self._poll.start(400)

    def _cancel_work(self):
        self._cancel = True
        self._cancel_ev.set()
        self.lab_st.setText("正在取消…（ffmpeg 会在 1 秒内停下）")

    def _request_close(self):
        if self.worker is not None and self.worker.is_alive():
            self._close_after = True
            self._cancel = True
            self._cancel_ev.set()
            self.hide()
        else:
            self._closed = True
            self.accept()

    def reject(self):
        self._request_close()

    def closeEvent(self, ev):
        if self.worker is not None and self.worker.is_alive():
            self._close_after = True
            self._cancel = True
            self._cancel_ev.set()
            ev.ignore()
            self.hide()
        else:
            self._closed = True
            ev.accept()

    def _tick(self):
        if self.worker is not None and not self.worker.is_alive():
            try:
                self._poll.stop()
            except Exception:
                pass
            self.b_go.setEnabled(True)
            self.b_cancel.setEnabled(False)
            if self._close_after:
                self._close_after = False
                self._closed = True
                self.accept()

    def _work(self, files, out, mode, q, h, ev):
        ok = fail = 0
        errs = []
        cancelled = False
        for i, f in enumerate(files, 1):
            if ev.is_set():
                cancelled = True
                break
            base = os.path.basename(f)
            self._say("正在转 %d/%d：%s" % (i, len(files), base))
            suffix = {"sdr": "SDR", "retag": "fix", "hdr": "HDR10"}[mode]
            dst = linkfish_video.free_name(
                os.path.join(out, linkfish_video.out_name(f, suffix)))
            tmp_dst = dst[:-4] + ".part.mp4" if dst.lower().endswith(".mp4") else dst + ".part"
            try:
                def cb(pct, sec, spd, _i=i):
                    tot = len(files)
                    overall = int(((_i - 1) * 100 + pct) / max(1, tot))
                    self._prog(overall, "%d/%d %s  ·  %d%%  %s"
                               % (_i, tot, base, pct, spd))
                if mode == "retag":
                    linkfish_video.retag(f, tmp_dst, cancel_event=ev)
                    self._prog(int(i * 100 / len(files)), "已修好 %s" % base)
                elif mode == "hdr":
                    linkfish_video.to_hdr(f, tmp_dst, cb, h, cancel_event=ev)
                else:
                    linkfish_video.to_sdr(f, tmp_dst, cb, q, h, cancel_event=ev)
                os.replace(tmp_dst, dst)
                ok += 1
            except Exception as e:
                if os.path.exists(tmp_dst):
                    try:
                        os.remove(tmp_dst)
                    except Exception:
                        pass
                if ev.is_set() or "已取消" in str(e):
                    cancelled = True
                    break
                fail += 1
                errs.append("%s：%s" % (base, str(e)[:160]))
        if cancelled:
            self._prog(0, "已取消转码（已完成 %d 个，未完成的临时文件已清理）" % ok)
            return
        self._prog(100, "")
        msg = "转好了 %d 个 → %s" % (ok, out)
        if fail:
            msg += "；%d 个失败（%s）" % (fail, "；".join(errs[:2]))
        self._say(msg)
        if ok and not self._close_after:
            try:
                self.sig_open.emit(out)
            except Exception:
                pass

    def _apply_prog(self, pct, txt):
        """主线程里执行的槽：更新进度条和状态字。"""
        if self._closed or self._close_after:
            return
        try:
            if pct is not None and int(pct) >= 0:
                self.pg.setValue(max(0, min(100, int(pct))))
            if txt:
                self.lab_st.setText(txt)
        except (RuntimeError, Exception):
            pass

    def _open_out(self, path):
        if self._closed or self._close_after or not self.isVisible():
            return
        try:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        except Exception:
            pass

    def _say(self, txt):
        # 以前这里是 QTimer.singleShot(0, f) 从工作线程改控件：那个定时器
        # 挂在没有事件循环的子线程上，回调永远不跑 —— 进度条一动不动就是这么来的。
        try:
            self.sig_prog.emit(-1, str(txt or ""))
        except Exception:
            pass

    def _prog(self, pct, txt):
        try:
            self.sig_prog.emit(int(pct), str(txt or ""))
        except Exception:
            pass


class ConvertCard(QFrame):
    """转换器模式里的一张大卡片。整块可点，不只是那个按钮。"""

    def __init__(self, icon, title, desc, btn_text, on_click, parent=None):
        QFrame.__init__(self, parent)
        self.setObjectName("ccard")
        self.setCursor(Qt.PointingHandCursor)
        self._click = on_click
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(10)
        ic = QLabel(icon)
        ic.setObjectName("cico")
        ic.setFixedWidth(34)
        head.addWidget(ic, 0, Qt.AlignTop)
        tt = QLabel(title)
        tt.setObjectName("ctitle")
        head.addWidget(tt, 1)
        v.addLayout(head)
        d = QLabel(desc)
        d.setObjectName("cdesc")
        d.setWordWrap(True)
        v.addWidget(d)
        row = QHBoxLayout()
        row.addStretch(1)
        b = QPushButton(btn_text)
        b.setObjectName("cbtn")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self._run())
        row.addWidget(b)
        v.addLayout(row)

    def _run(self):
        try:
            self._click()
        except Exception as e:
            QMessageBox.warning(self, "打不开", str(e)[:300])

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._run()
        QFrame.mouseReleaseEvent(self, ev)


def default_png_dir():
    """默认输出到「收件箱/JXR转PNG」，没有收件箱就用桌面。"""
    try:
        base = DATA
        inbox = os.path.join(base, "收件箱")
        if os.path.isdir(inbox):
            return os.path.join(inbox, "JXR转PNG")
    except Exception:
        pass
    try:
        return os.path.join(os.path.expanduser("~"), "Desktop", "JXR转PNG")
    except Exception:
        return os.getcwd()


class TaskBanner(QFrame):
    """主窗口顶部的后台任务横幅：解码/转码实时进度、取消、完成后提示。"""

    def __init__(self, store, parent=None):
        QFrame.__init__(self, parent)
        self.store = store
        self.setObjectName("taskbar")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(14, 8, 14, 9)
        self.v.setSpacing(6)
        self.rows = {}               # tid -> dict(widgets..., data=t)
        self.tasks = {}              # tid -> task dict（含 _until 保留期）
        self.setVisible(False)

    def feed(self, t):
        if not isinstance(t, dict) or not t.get("tid"):
            return
        tid = t["tid"]
        prev = self.tasks.get(tid) or {}
        if t.get("state") != "running":
            t["_until"] = prev.get("_until") or (time.time() + 8.0)
        self.tasks[tid] = t

    def refresh(self):
        now = time.time()
        for tid in list(self.tasks.keys()):
            t = self.tasks[tid]
            if t.get("state") != "running" and now > t.get("_until", 0):
                self.tasks.pop(tid, None)
                self._drop_row(tid)
        show_list = sorted(
            self.tasks.values(),
            key=lambda x: (0 if x.get("state") == "running" else 1, x.get("started") or 0))
        keep = set(t["tid"] for t in show_list)
        for tid in list(self.rows.keys()):
            if tid not in keep:
                self._drop_row(tid)
        for t in show_list:
            self._paint_row(t)
        vis = bool(show_list)
        self.setVisible(vis)
        if vis:
            self.show()

    def _drop_row(self, tid):
        r = self.rows.pop(tid, None)
        if r:
            self.v.removeWidget(r["w"])
            r["w"].deleteLater()

    def _paint_row(self, t):
        tid = t["tid"]
        state = t.get("state") or "running"
        running = state == "running"
        pct = int(t.get("pct") if t.get("pct") is not None else 0)
        label = t.get("label") or "任务"
        name = t.get("name") or ""
        if len(name) > 34:
            name = name[:31] + "…"
        if running:
            txt = label + ("：" + name if name else "")
        elif state == "done":
            txt = "✔ " + (t.get("msg") or (label + " 完成"))
        elif state == "cancelled":
            txt = "已取消：" + label
        else:
            txt = "✘ " + (t.get("msg") or (label + " 失败"))

        r = self.rows.get(tid)
        if r is None:
            w = QFrame()
            w.setStyleSheet("QFrame{background:transparent;border:0;}")
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(3)
            top = QHBoxLayout()
            top.setSpacing(8)
            l1 = QLabel()
            l1.setObjectName("tklabel")
            l1.setWordWrap(True)
            top.addWidget(l1, 1)
            st = QLabel()
            st.setObjectName("tksub")
            top.addWidget(st)
            b_open = QPushButton("打开目录")
            b_open.setObjectName("tkbtn")
            b_open.setCursor(Qt.PointingHandCursor)
            top.addWidget(b_open)
            b_c = QPushButton("取消")
            b_c.setObjectName("tkbtn")
            b_c.setCursor(Qt.PointingHandCursor)
            b_c.clicked.connect(lambda _=False, _tid=tid: self.store.cancel_task(_tid))
            top.addWidget(b_c)
            pg = QProgressBar()
            pg.setObjectName("tkpg")
            pg.setTextVisible(False)
            pg.setFixedHeight(6)
            v.addLayout(top)
            v.addWidget(pg)
            self.v.addWidget(w)
            r = {"w": w, "l1": l1, "st": st, "pg": pg, "bc": b_c, "bo": b_open}
            self.rows[tid] = r

        r["l1"].setText(txt)
        if state == "done":
            r["l1"].setStyleSheet("color:#6be39a;font-size:12px;")
        elif state == "error":
            r["l1"].setStyleSheet("color:#ff8080;font-size:12px;")
        else:
            r["l1"].setStyleSheet("color:#dbe6ff;font-size:12px;")
        if running:
            if pct < 0:
                r["pg"].setRange(0, 0)
                r["st"].setText("解码中…")
            else:
                r["pg"].setRange(0, 100)
                r["pg"].setValue(max(0, min(100, pct)))
                spd = t.get("speed") or ""
                r["st"].setText(("%d%%  %s" % (pct, spd)).strip())
            r["pg"].setVisible(True)
        else:
            r["pg"].setVisible(False)
            r["st"].setText("")
        r["bc"].setVisible(running)
        out_dir = t.get("out_dir") or ""
        can_open = (not running) and state == "done" and bool(out_dir) and os.path.isdir(out_dir)
        r["bo"].setVisible(can_open)
        if can_open:
            try:
                r["bo"].clicked.disconnect()
            except Exception:
                pass
            r["bo"].clicked.connect(
                lambda _=False, d=out_dir: QDesktopServices.openUrl(QUrl.fromLocalFile(d)))


class MainWindow(QMainWindow):
    def __init__(self):
        QMainWindow.__init__(self)
        self.setWindowTitle(APP_NAME)
        self.resize(560, 780)
        self.setMinimumSize(420, 520)
        self.setAcceptDrops(True)
        self.q = queue.Queue()

        global _thumb_store
        self.fish = core.Fish(DATA, None,
                              on_item=lambda it: self.q.put(it),
                              on_seen=lambda on: self.q.put({"_seen": on}),
                              on_raise=lambda: self.q.put({"_raise": True}),
                              on_flush=lambda it: self.q.put({"_flush": it}),
                              on_pc=lambda d: self.q.put(d))
        _thumb_store = self.fish.store
        self._task_states = {}
        self._tools = {}
        self.err = None

        # 先把窗口画出来，服务放到事件循环第一帧之后再起，
        # 这样点开就有界面，不用盯着空白等端口绑定。
        self.bubbles = {}
        self._drawn = set()          # id -> 气泡控件，落盘后原地替换
        self._build()
        self._render(self.fish.store.snapshot(local=True))

        self.tick = QTimer(self)
        self.tick.timeout.connect(self._drain)
        self.tick.start(120)

        self.stat = QTimer(self)
        self.stat.timeout.connect(self._refresh_status)
        self.stat.start(1000)
        self._refresh_status()

        self._install_drop_forwarders()
        self._tk_timer = QTimer(self)
        self._tk_timer.timeout.connect(self.task_bar.refresh)
        self._tk_timer.start(300)
        for t in self.fish.store.active_tasks():
            self.task_bar.feed(t)
        QTimer.singleShot(0, self._start_service)

    # ---------------- 界面 ----------------
    def _build(self):
        central = QWidget()
        central.setObjectName("central")
        # 整窗只在这里设一次样式表
        central.setStyleSheet(APP_QSS)
        self.setCentralWidget(central)
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # 顶栏
        bar = QFrame()
        bar.setObjectName("bar")
        bar.setFixedHeight(66)
        h = QHBoxLayout(bar)
        h.setContentsMargins(16, 10, 14, 10)
        h.setSpacing(10)

        self.dot = QLabel()
        self.dot.setFixedSize(10, 10)
        self._paint_dot(False)
        h.addWidget(self.dot, 0, Qt.AlignVCenter)

        box = QVBoxLayout()
        box.setSpacing(1)
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        self.sub = QLabel("启动中…")
        self.sub.setObjectName("sub")
        box.addWidget(title)
        box.addWidget(self.sub)
        h.addLayout(box, 1)

        _ip0 = lan_ip()
        self._addr_ok = bool(_ip0)
        self.addr = ("http://%s:%d/m" % (_ip0, self.fish.port)) if _ip0 else ""
        # 端口常显：不点任何东西也一眼看到现在跑的哪个端口
        self.port_tag = QLabel(":%d" % self.fish.port)
        self.port_tag.setObjectName("porttag")
        self.port_tag.setToolTip("当前服务端口 · 手机连的就是它")
        h.addWidget(self.port_tag, 0, Qt.AlignVCenter)

        b_addr = QPushButton("复制")
        b_addr.setToolTip("复制手机要访问的地址：" + self.addr)
        b_addr.setCursor(Qt.PointingHandCursor)
        b_addr.setObjectName("hbtn")
        b_addr.clicked.connect(self._copy_addr)
        h.addWidget(b_addr)

        b_box = QPushButton("收件箱")
        b_box.setCursor(Qt.PointingHandCursor)
        b_box.setObjectName("hbtn")
        b_box.clicked.connect(self._open_inbox)
        h.addWidget(b_box)

        b_set = QPushButton("设置")
        b_set.setCursor(Qt.PointingHandCursor)
        b_set.setObjectName("hbtn")
        b_set.setToolTip("内存/落盘模式、端口、GPU 加速、HDR 工具")
        b_set.clicked.connect(self._open_settings)
        h.addWidget(b_set)
        v.addWidget(bar)

        # 完整地址单独一行常显：顶栏宽度不够，塞副标题里会被按钮挤掉
        self.addr_bar = QLabel(self.addr or NO_ADDR)
        self.addr_bar.setObjectName("addrbar")
        self.addr_bar.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.addr_bar.setCursor(Qt.PointingHandCursor)
        self.addr_bar.setToolTip("手机浏览器打开这个地址 · 点一下复制")
        self.addr_bar.mousePressEvent = self._addr_press
        v.addWidget(self.addr_bar)

        self.task_bar = TaskBanner(self.fish.store)
        v.addWidget(self.task_bar)

        # 手机还没连上时，这里给本机的转换器（连上就自动收起）
        # 用户 2026-12-12：转换器不要做成独立窗口，要嵌在在线模式里。
        self.conv_panel = QFrame()
        self.conv_panel.setObjectName("convwrap")
        cv = QVBoxLayout(self.conv_panel)
        cv.setContentsMargins(14, 12, 14, 12)
        cv.setSpacing(8)
        ch = QLabel("手机还没连上？先用本地转换器")
        ch.setObjectName("chead")
        cv.addWidget(ch)
        cs = QLabel("两个都在本机跑，不用手机。手机一连上这块就自动收起。")
        cs.setObjectName("csub")
        cs.setWordWrap(True)
        cv.addWidget(cs)
        self.conv_gpu = QLabel("")
        self.conv_gpu.setObjectName("cgpu")
        self.conv_gpu.setWordWrap(True)
        cv.addWidget(self.conv_gpu)
        cv.addWidget(ConvertCard(
            "\U0001F3AC", "HDR 视频转码",
            "只修元数据（最快）、转 SDR（治发黑发灰）、转 HDR10。",
            "打开视频转码", lambda: self._open_tool(VideoDialog)))
        cv.addWidget(ConvertCard(
            "\U0001F5BC", "JXR / HDR 图片转 PNG",
            ".jxr / .wdp / .hdp / .hdr 批量转 PNG，可限定长边。",
            "打开图片转换", lambda: self._open_tool(JxrDialog)))
        self.conv_panel.setVisible(False)
        v.addWidget(self.conv_panel)

        # 消息流
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.flow = QWidget()
        self.flow.setObjectName("flow")
        self.fl = QVBoxLayout(self.flow)
        self.fl.setContentsMargins(14, 14, 14, 8)
        self.fl.setSpacing(10)
        self.fl.addStretch(1)
        self.scroll.setWidget(self.flow)
        v.addWidget(self.scroll, 1)

        # 底栏
        bot = QFrame()
        bot.setObjectName("bot")
        bl = QHBoxLayout(bot)
        bl.setContentsMargins(12, 10, 12, 12)
        bl.setSpacing(8)

        b_file = QPushButton("📎")
        b_file.setFixedSize(44, 44)
        b_file.setCursor(Qt.PointingHandCursor)
        b_file.setToolTip("选择文件发送（可多选）")
        b_file.setObjectName("bfile")
        b_file.clicked.connect(self._pick_files)
        bl.addWidget(b_file)

        self.input = Input()
        self.input.send.connect(self._send_text)
        bl.addWidget(self.input, 1)

        self.btn = QPushButton("发送")
        self.btn.setFixedSize(72, 44)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setObjectName("send")
        self.btn.clicked.connect(self._send_text)
        bl.addWidget(self.btn)
        v.addWidget(bot)

        self.input.setFocus()
        self.input.installEventFilter(self)

    def _start_service(self):
        """窗口已经上屏了，再起 HTTP/UDP 服务。"""
        try:
            self.fish.start()
        except Exception as e:
            self.err = str(e)
            self._warn()
            return
        self._refresh_status()

    def _raise_me(self):
        """另一个实例启动时请求把老窗口顶到前面。"""
        try:
            if self.isMinimized():
                self.showNormal()
            self.show()
            self.raise_()
            self.activateWindow()
            QApplication.alert(self, 1200)
        except Exception:
            pass

    def _paint_dot(self, online):
        pm = QPixmap(10, 10)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#3ddc84" if online else "#f0a020"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(0, 0, 9, 9)
        p.end()
        self.dot.setPixmap(pm)

    def _sync_addr(self):
        """端口或网卡变了就刷新地址。

        换 WiFi、换网段、插拔网线、开 VPN 都会让本机地址变，所以这里每次都
        重新要一遍网卡清单（核心里有 3 秒缓存，开销很小），一变就跟着变，
        不用重启程序、也不用用户自己去 ipconfig 里找。
        """
        try:
            ips = core.local_ips()
        except Exception:
            ips = []
        prim = ips[0]["ip"] if ips else ""
        port = self.fish.port
        sig = (prim, port, tuple(d["ip"] for d in ips[:4]))
        if getattr(self, "_addr_sig", None) == sig:
            return
        old = getattr(self, "_addr_sig", None)
        self._addr_sig = sig
        self._addr_ips = ips
        self._addr_ok = bool(prim)
        self.addr = ("http://%s:%d/m" % (prim, port)) if prim else ""
        try:
            self.port_tag.setText(":%d" % port)
            self.port_tag.setToolTip("当前服务端口 · 手机连的就是它")
        except Exception:
            pass
        try:
            self.addr_bar.setText(self.addr or NO_ADDR)
            self.addr_bar.setProperty("warn", "false" if prim else "true")
            self.addr_bar.style().unpolish(self.addr_bar)
            self.addr_bar.style().polish(self.addr_bar)
        except Exception:
            pass
        # 地址条不再是死文字：右键能看/复制本机其它网卡的地址
        try:
            if not prim:
                self.addr_bar.setToolTip(NO_ADDR_TIP)
            else:
                others = [d for d in ips[1:] if d.get("score", 0) > 0][:5]
                tip = ("%s\n手机浏览器打开这个地址 · 左键复制地址 · 右键看其它网卡"
                       % self.addr)
                if others:
                    tip += "\n\n本机还有：" + "、".join(
                        "%s（%s）" % (d["ip"], d["name"]) for d in others)
                elif len(ips) > 1:
                    tip += "\n\n（另有 %d 个网卡没连网线，已忽略）" % (len(ips) - 1)
                self.addr_bar.setToolTip(tip)
        except Exception:
            pass
        # 运行中地址变了，得让用户看得见（否则手机上突然连不上会一头雾水）
        if old and old[1] == port and old[0] != prim and prim:
            self._addr_note = "本机地址已变：%s → %s" % (old[0], prim)
            self._addr_note_until = time.time() + 12.0

    def _refresh_conv(self):
        """面板露出来时刷新一下编码方式文案（只在显示时才问 GPU）。"""
        try:
            if not self.conv_panel.isVisible():
                return
            if not linkfish_video.ready():
                self.conv_gpu.setText("\u26A0 没找到 ffmpeg，视频转码不可用；"
                                      "JXR 转 PNG 照样能用。")
                return
            self.conv_gpu.setText("视频编码：%s ｜ 解码：%s"
                                  % (self.fish.store._gpu_label(),
                                     linkfish_video.decode_label()))
        except Exception:
            pass

    def _refresh_status(self):
        if self.err:
            return
        self._sync_addr()
        on = self.fish.store.phone_online()
        self._paint_dot(on)
        note = ""
        if getattr(self, "_addr_note", "") and time.time() < getattr(
                self, "_addr_note_until", 0):
            note = " · " + self._addr_note
        if not getattr(self, "_addr_ok", True):
            self.sub.setText("未检测到局域网地址 · 端口 %d%s" % (self.fish.port, note))
        elif on:
            self.sub.setText("手机已连接 · 端口 %d%s" % (self.fish.port, note))
        else:
            self.sub.setText("等待手机连接 · 端口 %d%s" % (self.fish.port, note))
        try:
            _was = self.conv_panel.isVisible()
            self.conv_panel.setVisible(not on)
            if (not on) and not _was:
                QTimer.singleShot(60, self._refresh_conv)
        except Exception:
            pass
        self._tint_addr(bool(on))

    def _tint_addr(self, on):
        try:
            self.addr_bar.setProperty("on", "true" if on else "false")
            self.addr_bar.style().unpolish(self.addr_bar)
            self.addr_bar.style().polish(self.addr_bar)
        except Exception:
            pass

    def _warn(self):
        QMessageBox.warning(self, APP_NAME, "服务没能启动：\n%s" % self.err)

    # ---------------- 剪贴板 ----------------
    def eventFilter(self, obj, ev):
        if obj is self.input and ev.type() == QEvent.KeyPress:
            if ev.matches(QKeySequence.Paste):
                md = QApplication.clipboard().mimeData()
                if md.hasImage():
                    self._send_clip_image()
                    return True
                if md.hasUrls():
                    paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
                    if paths:
                        self._send_paths(paths)
                        return True
        return QMainWindow.eventFilter(self, obj, ev)

    def _send_clip_image(self):
        img = QApplication.clipboard().image()
        if img.isNull():
            return
        tmp = os.path.join(self.fish.store.outbox,
                           "剪贴板_%s.png" % time.strftime("%Y%m%d-%H%M%S"))
        try:
            img.save(tmp, "PNG")
        except Exception:
            return
        self._send_paths([tmp])

    # ---------------- 拖放 ----------------
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls() or ev.mimeData().hasImage():
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dropEvent(self, ev):
        md = ev.mimeData()
        if md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            if paths:
                self._send_paths(paths)
                ev.acceptProposedAction()
                return
        if md.hasImage():
            self._send_clip_image()
            ev.acceptProposedAction()

    # ---------- 拖放转发 ----------
    def _install_drop_forwarders(self):
        """滚动区视口、消息容器、输入框都装一遍，拖到哪儿都能收。

        Qt 的拖放事件只发给光标下最深的那个 widget，它要是不接受就会一路
        往上找。QTextEdit 默认是接受拖放的（会把文件名当文本插进去），
        滚动区的 viewport 又会把事件停在内部容器上，所以光在主窗口重写
        dropEvent 是不够的——用户拖到消息区中间经常什么反应都没有。
        """
        targets = []
        for obj in (getattr(self, "flow", None),
                    getattr(self, "scroll", None),
                    getattr(self, "input", None),
                    getattr(self, "fl", None)):
            if obj is None:
                continue
            try:
                if hasattr(obj, "viewport"):
                    targets.append(obj.viewport())
                targets.append(obj)
            except Exception:
                continue
        cw = self.centralWidget()
        if cw is not None:
            targets.append(cw)
        for w in targets:
            try:
                w.setAcceptDrops(True)
                w.installEventFilter(self)
            except Exception:
                continue

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            md = ev.mimeData()
            ok = md.hasUrls() or md.hasImage()
            if ok:
                if t == QEvent.Drop:
                    self.dropEvent(ev)
                else:
                    self.dragEnterEvent(ev)
                ev.setAccepted(True)
                return True
        return QMainWindow.eventFilter(self, obj, ev)

    # ---------------- 发送 ----------------
    def _pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择要发送的文件", "",
            "所有文件 (*.*)", None)
        if paths:
            self._send_paths(paths)

    def _send_text(self):
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.input.clear()
        it = self.fish.store.add("pc", "text", text=text)
        self._append(it)

    def _send_paths(self, paths):
        for p in paths:
            try:
                if not os.path.isfile(p):
                    continue
                size = os.path.getsize(p)
                name = os.path.basename(p)
                mime = core.mimetypes.guess_type(name)[0] or ""
                cat = core.guess_cat(name, mime)
                it = self.fish.store.add("pc", "file", name=name, size=size,
                                         mime=mime, path=p, cat=cat)
                self._append(it)
            except Exception:
                continue

    # ---------------- 渲染 ----------------
    def _append(self, it):
        if not isinstance(it, dict):
            return
        # 去重：本地发出一张图时，这里会插一次，队列回推（store.on_item）还会
        # 再来一次同一个 id，电脑端就显示成两张；手机端只收到 SSE 那一次所以
        # 只有一张。按 id（没有 id 就按 seq）去重，只留第一张。
        k = it.get("id") or ("#%s" % it.get("seq"))
        # 三重去重：id、seq、以及「名字+大小+时间戳」这个稳定指纹。
        # 前两个够用，但同一张图如果被两条不同路径各 add 一次（换了 id），
        # 指纹还能拦住，不至于画成两张。
        fp = None
        if it.get("kind") == "file":
            fp = "f|%s|%s|%s" % (it.get("name"), it.get("size"), it.get("ts"))
        if (k in self.bubbles or k in self._drawn
                or (fp and fp in self._drawn)):
            return
        self._drawn.add(k)
        if fp:
            self._drawn.add(fp)
        w = Bubble(it, it.get("side") == "pc", store=self.fish.store)
        iid = it.get("id")
        if iid:
            self.bubbles[iid] = w
        self.fl.insertWidget(self.fl.count() - 1, w)
        QTimer.singleShot(30, self._scroll_bottom)

    def _scroll_bottom(self):
        sb = self.scroll.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _render(self, snap):
        self.bubbles.clear()
        self._drawn = set()
        while self.fl.count() > 1:
            item = self.fl.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        for it in snap.get("items", []):
            w = Bubble(it, it.get("side") == "pc", store=self.fish.store)
            iid = w.item.get("id") if hasattr(w, "item") else None
            if iid:
                self.bubbles[iid] = w
            self.fl.insertWidget(self.fl.count() - 1, w)
        QTimer.singleShot(30, self._scroll_bottom)

    def _drain(self):
        got = 0
        while got < 60:
            try:
                obj = self.q.get_nowait()
            except queue.Empty:
                break
            got += 1
            if isinstance(obj, dict) and obj.get("_flush") is not None:
                self._swap_bubble(obj["_flush"])
                continue
            if isinstance(obj, dict) and obj.get("_seen") is not None:
                self._refresh_status()
                continue
            if isinstance(obj, dict) and obj.get("_raise"):
                self._raise_me()
                continue
            if isinstance(obj, dict) and obj.get("_task") is not None:
                t = obj["_task"]
                self.task_bar.feed(t)
                self._notify_task(t)
                continue
            if isinstance(obj, dict) and obj.get("_probe") is not None:
                b = self.bubbles.get(obj["_probe"])
                if b is not None:
                    b.set_video_info(obj.get("vsum") or "",
                                     bool(obj.get("vhdr")),
                                     obj.get("hdr_kind") or "")
                continue
            if isinstance(obj, dict) and obj.get("_gpu") is not None:
                if self.conv_panel.isVisible():
                    self._refresh_conv()
                continue
            self._append(obj)

    def _notify_task(self, t):
        """任务刚结束时给明确提醒；窗口在后台时闪任务栏，不弹模态框打断操作。"""
        tid = t.get("tid")
        prev = self._task_states.get(tid)
        state = t.get("state")
        self._task_states[tid] = state
        if state == "running" or prev in (None, state):
            return
        try:
            if state == "done":
                if not self.isActiveWindow():
                    QApplication.alert(self, 3000)
            elif state == "error" and t.get("kind") != "poster":
                QApplication.alert(self, 4000)
        except Exception:
            pass

    def _open_tool(self, cls):
        w = self._tools.get(cls)
        try:
            if w is not None and w.isVisible():
                w.raise_()
                w.activateWindow()
                return
        except RuntimeError:
            pass
        w = cls(self)
        w.setWindowModality(Qt.NonModal)
        self._tools[cls] = w
        w.show()
        w.raise_()
        w.activateWindow()

    # ---------------- 杂项 ----------------
    def _swap_bubble(self, it):
        """文件从内存落盘了，把同一个位置的气泡换成带「打开」按钮的版本。"""
        iid = it.get("id")
        old = self.bubbles.get(iid)
        if old is None:
            return
        try:
            idx = self.fl.indexOf(old)
            new = Bubble(it, it.get("side") == "pc", store=self.fish.store)
            self.fl.removeWidget(old)
            old.deleteLater()
            self.fl.insertWidget(idx if idx >= 0 else self.fl.count() - 1, new)
            self.bubbles[iid] = new
        except Exception:
            pass

    def _open_settings(self):
        d = SettingsDialog(self.fish.store, self.fish, self)
        d.exec()
        if d.port_result:
            self._switch_port(d.port_result)
        else:
            self._refresh_status()

    def _switch_port(self, port):
        """换了端口：重启 HTTP/UDP 服务，界面上的地址跟着变。"""
        try:
            self.fish.restart(port)
            self.err = None
        except Exception as e:
            self.err = str(e)
            self._warn()
            return
        self._sync_addr()
        self._refresh_status()
        self.sub.setText("端口已切到 %d · %s"
                         % (port, self.addr or "但还没有局域网地址"))
        QTimer.singleShot(2600, self._refresh_status)

    def _addr_press(self, ev):
        """左键复制当前地址，右键列出本机所有网卡的地址。"""
        try:
            if ev.button() == Qt.RightButton:
                self._addr_menu()
                return
        except Exception:
            pass
        self._copy_addr()

    def _addr_menu(self):
        m = QMenu(self)
        a0 = m.addAction(("复制  " + self.addr) if self.addr
                         else "（现在还探测不到局域网地址）")
        a0.setEnabled(bool(self.addr))
        a0.triggered.connect(self._copy_addr)
        ips = getattr(self, "_addr_ips", []) or []
        others = [d for d in ips if ("http://%s:%d/m" % (d["ip"], self.fish.port))
                  != self.addr]
        if others:
            m.addSeparator()
            for d in others:
                u = "http://%s:%d/m" % (d["ip"], self.fish.port)
                act = m.addAction("%s   （%s）" % (u, d["name"]))
                act.triggered.connect(
                    lambda _c=False, url=u: self._copy_url(url))
        m.addSeparator()
        act = m.addAction("重新探测本机地址")
        act.triggered.connect(self._rescan_addr)
        try:
            m.exec(self.addr_bar.mapToGlobal(self.addr_bar.rect().bottomLeft()))
        except Exception:
            pass

    def _copy_url(self, url):
        QGuiApplication.clipboard().setText(url)
        self.sub.setText("地址已复制 · %s" % url)

    def _rescan_addr(self):
        try:
            core.local_ips(refresh=True)
        except Exception:
            pass
        self._addr_sig = None
        self._sync_addr()
        self.sub.setText("已重新探测 · %s" % (self.addr or "仍然没有局域网地址"))

    def _copy_addr(self):
        if not self.addr:
            self.sub.setText("还没有局域网地址，没东西可复制")
            QTimer.singleShot(2600, self._refresh_status)
            return
        QGuiApplication.clipboard().setText(self.addr)
        self.sub.setText("地址已复制 · %s" % self.addr)
        QTimer.singleShot(2200, self._refresh_status)

    def _open_inbox(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.fish.store.inbox))

    def closeEvent(self, ev):
        try:
            self.fish.stop()
        except Exception:
            pass
        ev.accept()


def main():
    # 单实例：第二次双击只是把已经开着的那个窗口顶上来，不会开第二份
    if not instance_guard():
        raise_existing()
        return 0

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(True)
    w = MainWindow()
    w.show()
    rc = app.exec()
    try:
        w.fish.stop()
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
