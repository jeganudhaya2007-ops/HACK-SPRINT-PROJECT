"""Generate valid binary STL enclosure files and orthographic PNG blueprint views.

Uses numpy + matplotlib only (no OpenSCAD/FreeCAD CLI required).
Note: STEP export is NOT supported by this script; use CAD/source/genosecure_enclosure.scad
in OpenSCAD/FreeCAD if STEP conversion is needed later.
"""
import os
import struct
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

CAD_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STL_DIR = os.path.join(CAD_DIR, "STL")
RENDER_DIR = os.path.join(CAD_DIR, "renders")
os.makedirs(STL_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)

W, D, H_BASE, T = 130.0, 90.0, 34.0, 2.5


def box_triangles(x0, y0, z0, x1, y1, z1):
    v = np.array([
        [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
        [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1],
    ], dtype=np.float32)
    faces = [
        (0, 2, 1), (0, 3, 2),  # bottom
        (4, 5, 6), (4, 6, 7),  # top
        (0, 1, 5), (0, 5, 4),  # front
        (2, 3, 7), (2, 7, 6),  # back
        (0, 4, 7), (0, 7, 3),  # left
        (1, 2, 6), (1, 6, 5),  # right
    ]
    return np.array([v[list(f)] for f in faces], dtype=np.float32)


def write_binary_stl(path, tris, header_text):
    header = header_text.encode("ascii")[:80].ljust(80, b" ")
    with open(path, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(tris)))
        for t in tris:
            n = np.cross(t[1] - t[0], t[2] - t[0])
            norm = np.linalg.norm(n)
            if norm > 0:
                n = n / norm
            f.write(struct.pack("<12fH", n[0], n[1], n[2],
                                t[0, 0], t[0, 1], t[0, 2],
                                t[1, 0], t[1, 1], t[1, 2],
                                t[2, 0], t[2, 1], t[2, 2], 0))


def build_base_tris():
    parts = [
        box_triangles(0, 0, 0, W, D, T),                    # floor
        box_triangles(0, 0, T, W, T, H_BASE),               # front wall
        box_triangles(0, D - T, T, W, D, H_BASE),           # back wall
        box_triangles(W - T, T, T, W, D - T, H_BASE),       # right wall
        # Left wall split around USB cutout (y: 37..53, z: 8..18)
        box_triangles(0, T, T, T, 37, H_BASE),
        box_triangles(0, 53, T, T, D - T, H_BASE),
        box_triangles(0, 37, T, T, 53, 8),
        box_triangles(0, 37, 18, T, 53, H_BASE),
    ]
    # 4 corner mounting bosses
    for cx, cy in [(8, 8), (W - 8, 8), (8, D - 8), (W - 8, D - 8)]:
        parts.append(box_triangles(cx - 3.5, cy - 3.5, T, cx + 3.5, cy + 3.5, H_BASE - 2))
    return np.concatenate(parts, axis=0)


def build_lid_tris():
    parts = [
        box_triangles(0, 0, 0, W, D, T),
        # Raised NFC tap-zone border frame (top right: x 60..116, y 48..80)
        box_triangles(60, 48, T, 116, 50, T + 1.0),
        box_triangles(60, 78, T, 116, 80, T + 1.0),
        box_triangles(60, 50, T, 62, 78, T + 1.0),
        box_triangles(114, 50, T, 116, 78, T + 1.0),
        # Inner lip rim
        box_triangles(T + 0.4, T + 0.4, -3.5, W - T - 0.4, T + 2.4, 0),
        box_triangles(T + 0.4, D - T - 2.4, -3.5, W - T - 0.4, D - T - 0.4, 0),
        box_triangles(T + 0.4, T + 2.4, -3.5, T + 2.4, D - T - 2.4, 0),
        box_triangles(W - T - 2.4, T + 2.4, -3.5, W - T - 0.4, D - T - 2.4, 0),
    ]
    return np.concatenate(parts, axis=0)


def render_views(base_tris, lid_tris):
    fig = plt.figure(figsize=(13, 9), facecolor="white")
    fig.suptitle("GenoSecure Edge Device Enclosure — Orthographic & 3D Preview (130 x 90 x 36.5 mm)", fontsize=14, fontweight="bold")

    # Top View (Lid layout)
    ax1 = fig.add_subplot(2, 2, 1)
    ax1.set_title("Top View (Lid Layout)")
    ax1.add_patch(Rectangle((0, 0), W, D, fill=True, facecolor="#e2e8f0", edgecolor="#0d2137", lw=2))
    ax1.add_patch(Rectangle((16, 54), 28, 16, facecolor="#091522", edgecolor="#0284c7", lw=1.5))
    ax1.text(30, 62, "OLED", color="#6ee7ff", ha="center", va="center", fontsize=8, fontweight="bold")
    ax1.add_patch(Circle((22, 34), 3, facecolor="#16a34a", edgecolor="#14532d"))
    ax1.text(22, 27, "G", ha="center", fontsize=7)
    ax1.add_patch(Circle((38, 34), 3, facecolor="#dc2626", edgecolor="#7f1d1d"))
    ax1.text(38, 27, "R", ha="center", fontsize=7)
    ax1.add_patch(Circle((30, 18), 4, facecolor="#2563eb", edgecolor="#1e3a8a"))
    ax1.text(30, 10, "BTN", ha="center", fontsize=7)
    ax1.add_patch(Rectangle((60, 48), 56, 32, fill=False, edgecolor="#16a34a", lw=2))
    ax1.text(88, 64, "PN532 NFC\nTap Zone", ha="center", va="center", fontsize=8, color="#14532d", fontweight="bold")
    ax1.add_patch(Rectangle((72, 16), 22, 26, fill=False, edgecolor="#d97706", ls="--", lw=1.5))
    ax1.text(83, 29, "FP*\nTBD", ha="center", va="center", fontsize=7, color="#92400e")
    for cx, cy in [(8, 8), (W - 8, 8), (8, D - 8), (W - 8, D - 8)]:
        ax1.add_patch(Circle((cx, cy), 2, facecolor="white", edgecolor="#334155"))
    ax1.set_xlim(-10, W + 10)
    ax1.set_ylim(-10, D + 12)
    ax1.set_aspect("equal")
    ax1.set_xlabel("Width (mm)")
    ax1.set_ylabel("Depth (mm)")
    ax1.grid(True, alpha=0.25)

    # Front View
    ax2 = fig.add_subplot(2, 2, 2)
    ax2.set_title("Front View")
    ax2.add_patch(Rectangle((0, 0), W, H_BASE, facecolor="#cbd5e1", edgecolor="#0d2137", lw=2))
    ax2.add_patch(Rectangle((0, H_BASE), W, T, facecolor="#94a3b8", edgecolor="#0d2137", lw=2))
    ax2.add_patch(Rectangle((60, H_BASE + T), 56, 1.0, facecolor="#16a34a", edgecolor="#14532d"))
    ax2.annotate("Base: 34 mm", xy=(W / 2, H_BASE / 2), ha="center", va="center", fontsize=9)
    ax2.annotate("Lid: 2.5 mm", xy=(W / 2, H_BASE + T + 3), ha="center", fontsize=8)
    ax2.set_xlim(-10, W + 10)
    ax2.set_ylim(-5, H_BASE + 15)
    ax2.set_aspect("equal")
    ax2.set_xlabel("Width (mm)")
    ax2.set_ylabel("Height (mm)")
    ax2.grid(True, alpha=0.25)

    # Side View (Left — USB Cutout)
    ax3 = fig.add_subplot(2, 2, 3)
    ax3.set_title("Left Side View (USB Power Cutout)")
    ax3.add_patch(Rectangle((0, 0), D, H_BASE, facecolor="#cbd5e1", edgecolor="#0d2137", lw=2))
    ax3.add_patch(Rectangle((0, H_BASE), D, T, facecolor="#94a3b8", edgecolor="#0d2137", lw=2))
    ax3.add_patch(Rectangle((37, 8), 16, 10, facecolor="#0f172a", edgecolor="#0284c7", lw=1.5))
    ax3.text(45, 22, "USB\n16x10 mm", ha="center", fontsize=8)
    ax3.set_xlim(-10, D + 10)
    ax3.set_ylim(-5, H_BASE + 15)
    ax3.set_aspect("equal")
    ax3.set_xlabel("Depth (mm)")
    ax3.set_ylabel("Height (mm)")
    ax3.grid(True, alpha=0.25)

    # 3D Isometric Preview
    ax4 = fig.add_subplot(2, 2, 4, projection="3d")
    ax4.set_title("3D Preview (Base + Raised Lid)")
    ax4.add_collection3d(Poly3DCollection(base_tris, facecolors="#94a3b8", edgecolors="#1e293b", linewidths=0.3, alpha=0.85))
    lid_raised = lid_tris.copy()
    lid_raised[:, :, 2] += H_BASE + 12.0
    ax4.add_collection3d(Poly3DCollection(lid_raised, facecolors="#60a5fa", edgecolors="#0d2137", linewidths=0.3, alpha=0.8))
    ax4.set_xlim(0, W)
    ax4.set_ylim(0, D)
    ax4.set_zlim(0, H_BASE + 22)
    ax4.set_xlabel("X (mm)")
    ax4.set_ylabel("Y (mm)")
    ax4.set_zlabel("Z (mm)")
    ax4.view_init(elev=25, azim=-50)

    fig.text(0.5, 0.01, "Note: Programmatically generated STL/preview from numpy + matplotlib. *FP cutout is optional/TBD until physical sensor BoM is confirmed.", ha="center", fontsize=8.5, color="#475569")
    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    out = os.path.join(RENDER_DIR, "enclosure_views.png")
    plt.savefig(out, dpi=140)
    plt.close(fig)
    return out


if __name__ == "__main__":
    base_tris = build_base_tris()
    lid_tris = build_lid_tris()
    base_path = os.path.join(STL_DIR, "genosecure_base.stl")
    lid_path = os.path.join(STL_DIR, "genosecure_lid.stl")
    write_binary_stl(base_path, base_tris, "GenoSecure Base Enclosure 130x90x34mm")
    write_binary_stl(lid_path, lid_tris, "GenoSecure Lid Enclosure 130x90x2.5mm")
    img_path = render_views(base_tris, lid_tris)
    print(f"Generated: {base_path} ({len(base_tris)} tris)")
    print(f"Generated: {lid_path} ({len(lid_tris)} tris)")
    print(f"Generated: {img_path}")
