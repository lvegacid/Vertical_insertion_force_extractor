# -*- coding: utf-8 -*-
"""
Plot Parametric Force Extraction Results

Standalone script to visualize exported .txt files from COMSOL parametric force extraction.
Generates multi-view plots exactly matching Force_extractor_assembly.py style.

Usage:
    python plot_parametric_forces.py [folder_or_file]
    
    - If folder: finds .txt file in that folder
    - If file: processes that .txt file
    - Generates PNG plots automatically
"""

import os
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from mpl_toolkits.mplot3d import Axes3D
import tkinter as tk
from tkinter import filedialog
import warnings

warnings.filterwarnings('ignore')


def read_force_txt(filepath):
    """
    Read exported force .txt file from parametric extraction.
    
    Expected columns:
        Magnet number, Fx, Fy, Fz, Tx, Ty, Tz, 
        PosX, PosY, PosZ, ...
    """
    try:
        data = pd.read_csv(filepath, sep='\t', skipinitialspace=True)
        
        # Validate minimum column count
        if data.shape[1] < 10:
            print(f"Error: File {filepath} has only {data.shape[1]} columns")
            print(f"Expected at least 10 columns (Magnet, Fx, Fy, Fz, Tx, Ty, Tz, PosX, PosY, PosZ)")
            print(f"This may be a summary table file (_Table). Please provide the raw force data file.")
            return None
        
        return data
    except Exception as e:
        print(f"Error reading file: {e}")
        return None


def plot_component_separate(pos_x, pos_y, pos_z, magnet_num, component_data, 
                            label, title, output_path, 
                            xlim_global=None, ylim_global=None, zlim_global=None,
                            vertical_axis='Z', dx_mm=1.0, dy_mm=1.0, dz_mm=1.0,
                            colorbar_vmin=None, colorbar_vmax=None):
    """
    Create 3D and 2D projection plots for a single component.
    Global metric scaling: same real distance = same visible distance everywhere.
    
    Parameters:
    - label: string for colorbar (e.g., "Fx [N]", "|F| [N]")
    - title: plot title
    - output_path: where to save PNG
    - xlim_global, ylim_global, zlim_global: global axis limits
    - vertical_axis: 'X', 'Y', or 'Z' - which axis should point up
    - dx_mm, dy_mm, dz_mm: real data ranges (NOT normalized)
    - colorbar_vmin, colorbar_vmax: global colorbar ranges (if provided, used instead of local)
    """
    
    # Determine colormap and scale based on whether it's a magnitude or component
    is_magnitude = "|" in label or "Norm" in label.lower()
    
    if colorbar_vmin is not None and colorbar_vmax is not None:
        # Use provided global colorbar ranges
        vmin = colorbar_vmin
        vmax = colorbar_vmax
        cmap = 'hot_r' if is_magnitude else 'seismic'
    elif is_magnitude:
        # Magnitudes: use hot_r colormap with 0 to max scale
        vmin = np.min(component_data)
        vmax = np.max(component_data)
        cmap = 'hot_r'
    else:
        # Components: use seismic colormap with signed scale
        vmax = np.max(np.abs(component_data))
        vmin = -vmax
        cmap = 'seismic'
    
    if vmax == 0:
        vmax = 1.0
    
    # Find max/min indices
    imax = np.argmax(component_data)
    imin = np.argmin(component_data)
    
    # Safe magnet number display (fallback to index if NaN)
    max_magnet_label = f"M{int(magnet_num[imax])}" if not np.isnan(magnet_num[imax]) else f"idx{imax}"
    min_magnet_label = f"M{int(magnet_num[imin])}" if not np.isnan(magnet_num[imin]) else f"idx{imin}"
    
    # Use global limits if provided, else use data limits
    if xlim_global is None:
        x_lim = (np.min(pos_x), np.max(pos_x))
    else:
        x_lim = xlim_global
    
    if ylim_global is None:
        y_lim = (np.min(pos_y), np.max(pos_y))
    else:
        y_lim = ylim_global
    
    if zlim_global is None:
        z_lim = (np.min(pos_z), np.max(pos_z))
    else:
        z_lim = zlim_global
    
    # Calculate actual data ranges
    dx = x_lim[1] - x_lim[0]
    dy = y_lim[1] - y_lim[0]
    dz = z_lim[1] - z_lim[0]
    
    # Find max dimension for reference
    max_dim = max(dx, dy, dz)
    
    # Calculate panel sizes based on data ranges
    # Fixed scale: pixels per meter (global)
    ppm = 150  # pixels per meter (scales all panels uniformly)
    
    w_3d = max(dx, dy) * ppm
    h_3d = max(dx, dy) * ppm  # Use same height as width for square 3D area
    
    w_xy = dx * ppm
    h_xy = dy * ppm
    
    w_xz = dx * ppm
    h_xz = dz * ppm
    
    w_yz = dy * ppm
    h_yz = dz * ppm
    
    w_cb = 20  # Colorbar width
    spacing = 80  # Increased spacing to prevent overlap
    
    # Total figure dimensions
    fig_width = w_3d + w_xy + w_xz + w_yz + w_cb + spacing * 5
    fig_height = max(h_3d, h_xy, h_xz, h_yz) + 100  # Extra space for title/labels
    
    # Create figure
    fig = plt.figure(figsize=(fig_width/100, fig_height/100), dpi=100)
    
    # Calculate normalized positions (0 to 1 in figure coordinates)
    left_start = 40 / fig_width
    bottom_start = 40 / fig_height
    
    pos_3d_left = left_start
    pos_xy_left = pos_3d_left + (w_3d + spacing) / fig_width
    pos_xz_left = pos_xy_left + (w_xy + spacing) / fig_width
    pos_yz_left = pos_xz_left + (w_xz + spacing) / fig_width
    pos_cb_left = pos_yz_left + (w_yz + spacing) / fig_width
    
    w_3d_fig = w_3d / fig_width
    h_3d_fig = h_3d / fig_height
    w_xy_fig = w_xy / fig_width
    h_xy_fig = h_xy / fig_height
    w_xz_fig = w_xz / fig_width
    h_xz_fig = h_xz / fig_height
    w_yz_fig = w_yz / fig_width
    h_yz_fig = h_yz / fig_height
    w_cb_fig = w_cb / fig_width
    h_cb_fig = min(h_xy_fig, h_xz_fig, h_yz_fig)
    
    # ===== 3D Scatter Plot with Rotation =====
    ax3d = fig.add_axes([pos_3d_left, bottom_start, w_3d_fig, h_3d_fig], 
                        projection='3d')
    
    # Rotate axes based on vertical_axis selection
    if vertical_axis.upper() == 'X':
        scatter_pos = (pos_y, pos_z, pos_x)
        scatter_imax = (pos_y[imax], pos_z[imax], pos_x[imax])
        scatter_imin = (pos_y[imin], pos_z[imin], pos_x[imin])
        xlabel, ylabel, zlabel = "y [m]", "z [m]", "x [m]"
        xlim, ylim, zlim = y_lim, z_lim, x_lim
    elif vertical_axis.upper() == 'Y':
        scatter_pos = (pos_x, pos_z, pos_y)
        scatter_imax = (pos_x[imax], pos_z[imax], pos_y[imax])
        scatter_imin = (pos_x[imin], pos_z[imin], pos_y[imin])
        xlabel, ylabel, zlabel = "x [m]", "z [m]", "y [m]"
        xlim, ylim, zlim = x_lim, z_lim, y_lim
    else:  # Z is vertical (default)
        scatter_pos = (pos_x, pos_y, pos_z)
        scatter_imax = (pos_x[imax], pos_y[imax], pos_z[imax])
        scatter_imin = (pos_x[imin], pos_y[imin], pos_z[imin])
        xlabel, ylabel, zlabel = "x [m]", "y [m]", "z [m]"
        xlim, ylim, zlim = x_lim, y_lim, z_lim
    
    sc = ax3d.scatter(*scatter_pos, c=component_data, cmap=cmap,
                      vmin=vmin, vmax=vmax, s=40, edgecolors='lightgray', linewidth=0.5)
    
    ax3d.scatter(*scatter_imax, s=180, marker='^',
                facecolor='maroon', edgecolor='black', linewidth=2, zorder=10)
    ax3d.scatter(*scatter_imin, s=180, marker='v',
                facecolor='navy', edgecolor='black', linewidth=2, zorder=10)
    
    # Set 3D aspect with real data ranges (must match displayed coordinates after rotation)
    if vertical_axis.upper() == 'X':
        # Displayed coords: (y, z, x) → aspect ratios must match [dy, dz, dx]
        box_aspect_ranges = [dy, dz, dx]
    elif vertical_axis.upper() == 'Y':
        # Displayed coords: (x, z, y) → aspect ratios must match [dx, dz, dy]
        box_aspect_ranges = [dx, dz, dy]
    else:  # Z is vertical (default)
        # Displayed coords: (x, y, z) → aspect ratios must match [dx, dy, dz]
        box_aspect_ranges = [dx, dy, dz]
    
    ax3d.set_box_aspect(box_aspect_ranges)
    ax3d.set_proj_type('ortho')  # Orthographic projection preserves true proportions
    ax3d.view_init(elev=20, azim=45)  # Viewing angle that clearly shows elongated dimensions
    
    ax3d.set_xlim(xlim)
    ax3d.set_ylim(ylim)
    ax3d.set_zlim(zlim)
    ax3d.set_xlabel(xlabel)
    ax3d.set_ylabel(ylabel)
    ax3d.set_zlabel(zlabel)
    
    # Add legend with MAX and MIN
    leg = ax3d.legend(handles=[
        Line2D([0], [0], marker='^', color='w',
               markerfacecolor='maroon', markeredgecolor='black',
               markersize=9, linestyle='None',
               label=f"MAX: {component_data[imax]:.2f} ({max_magnet_label})"),
        Line2D([0], [0], marker='v', color='w',
               markerfacecolor='navy', markeredgecolor='black',
               markersize=9, linestyle='None',
               label=f"MIN: {component_data[imin]:.2f} ({min_magnet_label})")
    ], loc='upper right', frameon=True)
    
    leg.get_frame().set_facecolor('white')
    leg.get_frame().set_alpha(0.9)
    leg.get_frame().set_edgecolor('black')
    
    # ===== XY Projection =====
    ax = fig.add_axes([pos_xy_left, bottom_start, w_xy_fig, h_xy_fig])
    ax.scatter(pos_x, pos_y, c=component_data, cmap=cmap,
              vmin=vmin, vmax=vmax, s=40, edgecolors='lightgray', linewidth=0.5)
    ax.scatter(pos_x[imax], pos_y[imax], s=130, marker='^',
              facecolor='maroon', edgecolor='black', linewidth=1.5)
    ax.scatter(pos_x[imin], pos_y[imin], s=130, marker='v',
              facecolor='navy', edgecolor='black', linewidth=1.5)
    ax.set_xlim(x_lim)
    ax.set_ylim(y_lim)
    ax.set_aspect('equal', adjustable='datalim')
    ax.set_xlabel("x [m]")
    ax.set_ylabel("y [m]")
    
    # ===== XZ Projection =====
    ax = fig.add_axes([pos_xz_left, bottom_start, w_xz_fig, h_xz_fig])
    ax.scatter(pos_x, pos_z, c=component_data, cmap=cmap,
              vmin=vmin, vmax=vmax, s=40, edgecolors='lightgray', linewidth=0.5)
    ax.scatter(pos_x[imax], pos_z[imax], s=130, marker='^',
              facecolor='maroon', edgecolor='black', linewidth=1.5)
    ax.scatter(pos_x[imin], pos_z[imin], s=130, marker='v',
              facecolor='navy', edgecolor='black', linewidth=1.5)
    ax.set_xlim(x_lim)
    ax.set_ylim(z_lim)
    ax.set_aspect('equal', adjustable='datalim')
    ax.set_xlabel("x [m]")
    ax.set_ylabel("z [m]")
    
    # ===== YZ Projection =====
    ax = fig.add_axes([pos_yz_left, bottom_start, w_yz_fig, h_yz_fig])
    ax.scatter(pos_y, pos_z, c=component_data, cmap=cmap,
              vmin=vmin, vmax=vmax, s=40, edgecolors='lightgray', linewidth=0.5)
    ax.scatter(pos_y[imax], pos_z[imax], s=130, marker='^',
              facecolor='maroon', edgecolor='black', linewidth=1.5)
    ax.scatter(pos_y[imin], pos_z[imin], s=130, marker='v',
              facecolor='navy', edgecolor='black', linewidth=1.5)
    ax.set_xlim(y_lim)
    ax.set_ylim(z_lim)
    ax.set_aspect('equal', adjustable='datalim')
    ax.set_xlabel("y [m]")
    ax.set_ylabel("z [m]")
    
    # ===== Colorbar =====
    ax_cb = fig.add_axes([pos_cb_left, bottom_start, w_cb_fig, h_cb_fig])
    cbar = fig.colorbar(sc, cax=ax_cb)
    cbar.set_label(label)
    
    fig.suptitle(title, fontsize=15, y=0.98)
    
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    """Main entry point with file picker or command-line argument."""
    
    filepath = None
    vertical_axis = 'Z'  # Default
    xlim_global = None
    ylim_global = None
    zlim_global = None
    dx_max_global = None  # Maximum dimensions across all files
    dy_max_global = None
    dz_max_global = None
    colorbar_ranges = {}  # Dict: {metric: (vmin, vmax), ...}
    
    # Check if file path provided as command-line argument
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if not os.path.exists(arg):
            print(f"Error: Path not found: {arg}")
            return
        
        # Check for vertical-axis parameter
        if '--vertical-axis' in sys.argv:
            idx = sys.argv.index('--vertical-axis')
            if idx + 1 < len(sys.argv):
                vertical_axis = sys.argv[idx + 1].upper()
        
        # Check for global limits parameters
        if '--xlim' in sys.argv:
            idx = sys.argv.index('--xlim')
            if idx + 2 < len(sys.argv):
                xlim_global = (float(sys.argv[idx + 1]), float(sys.argv[idx + 2]))
        
        if '--ylim' in sys.argv:
            idx = sys.argv.index('--ylim')
            if idx + 2 < len(sys.argv):
                ylim_global = (float(sys.argv[idx + 1]), float(sys.argv[idx + 2]))
        
        if '--zlim' in sys.argv:
            idx = sys.argv.index('--zlim')
            if idx + 2 < len(sys.argv):
                zlim_global = (float(sys.argv[idx + 1]), float(sys.argv[idx + 2]))
        
        # Check for global maximum dimensions (--dmax dx_max dy_max dz_max)
        if '--dmax' in sys.argv:
            idx = sys.argv.index('--dmax')
            if idx + 3 < len(sys.argv):
                try:
                    dx_max_global = float(sys.argv[idx + 1])
                    dy_max_global = float(sys.argv[idx + 2])
                    dz_max_global = float(sys.argv[idx + 3])
                except:
                    pass
        
        # Check for colorbar range parameters (--colorbar-fx vmin vmax, etc.)
        for metric in ["fx", "fy", "fz", "tx", "ty", "tz", "normf", "normt"]:
            param = f"--colorbar-{metric}"
            if param in sys.argv:
                idx = sys.argv.index(param)
                if idx + 2 < len(sys.argv):
                    try:
                        vmin = float(sys.argv[idx + 1])
                        vmax = float(sys.argv[idx + 2])
                        # Map lowercase to CONSISTENT metric names (all lowercase)
                        # "fx" -> "fx", "normf" -> "normf"
                        metric_normalized = metric.lower()  # Keep lowercase
                        colorbar_ranges[metric_normalized] = (vmin, vmax)
                    except:
                        pass
        
        # If argument is a folder, find .txt file in it
        if os.path.isdir(arg):
            txt_files = [f for f in os.listdir(arg) if f.endswith('.txt') and '_Table' not in f]
            if not txt_files:
                print(f"Error: No raw .txt files found in folder: {arg}")
                return
            # Use the first .txt file found (should be the raw force data)
            filepath = os.path.join(arg, txt_files[0])
            print(f"Found .txt file: {filepath}")
        else:
            filepath = arg
    else:
        # Try to use file picker dialog
        try:
            root = tk.Tk()
            root.withdraw()
            filepath = filedialog.askopenfilename(
                title="Select exported .txt file",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            root.destroy()
        except Exception as e:
            print(f"File picker failed: {e}")
            filepath = None
        
        # If file picker failed or cancelled, prompt for manual input
        if not filepath:
            print("\nNo file selected via dialog.")
            filepath = input("Enter path to .txt file (or 'q' to exit): ").strip()
            if filepath.lower() == 'q' or not filepath:
                print("Exiting.")
                return
            if not os.path.exists(filepath):
                print(f"Error: File not found: {filepath}")
                return
    
    print(f"\n{'='*60}")
    print(f"Processing: {filepath}")
    print(f"Vertical axis: {vertical_axis}")
    print(f"{'='*60}\n")
    
    # Read data
    data = read_force_txt(filepath)
    if data is None:
        return
    
    # Extract components using column positions (not names to avoid header issues)
    magnet_num = pd.to_numeric(data.iloc[:, 0], errors='coerce').values  # Column 0 - convert to numeric
    Fx = pd.to_numeric(data.iloc[:, 1], errors='coerce').values           # Column 1
    Fy = pd.to_numeric(data.iloc[:, 2], errors='coerce').values           # Column 2
    Fz = pd.to_numeric(data.iloc[:, 3], errors='coerce').values           # Column 3
    Tx = pd.to_numeric(data.iloc[:, 4], errors='coerce').values           # Column 4
    Ty = pd.to_numeric(data.iloc[:, 5], errors='coerce').values           # Column 5
    Tz = pd.to_numeric(data.iloc[:, 6], errors='coerce').values           # Column 6
    posX = pd.to_numeric(data.iloc[:, 7], errors='coerce').values         # Column 7
    posY = pd.to_numeric(data.iloc[:, 8], errors='coerce').values         # Column 8
    posZ = pd.to_numeric(data.iloc[:, 9], errors='coerce').values         # Column 9
    
    output_dir = os.path.dirname(filepath)
    base_filename = os.path.splitext(os.path.basename(filepath))[0]
    
    print(f"Magnet count: {len(magnet_num)}")
    print(f"Output directory: {output_dir}\n")
    
    # Use global limits if provided, else calculate from data
    if xlim_global is None:
        x_lim_global = (np.min(posX), np.max(posX))
    else:
        x_lim_global = xlim_global
    
    if ylim_global is None:
        y_lim_global = (np.min(posY), np.max(posY))
    else:
        y_lim_global = ylim_global
    
    if zlim_global is None:
        z_lim_global = (np.min(posZ), np.max(posZ))
    else:
        z_lim_global = zlim_global
    
    # Calculate dimensions in real coordinates
    dx_actual = np.max(posX) - np.min(posX)
    dy_actual = np.max(posY) - np.min(posY)
    dz_actual = np.max(posZ) - np.min(posZ)
    
    # For axis limits: use GLOBAL limits if provided (--xlim, --ylim, --zlim)
    # These are passed as exact axis limits from Parametric_sweep_viewer.py
    # They represent the TRUE global extremes from ALL files
    if xlim_global is not None:
        x_lim_plot = xlim_global
    else:
        x_lim_plot = (np.min(posX), np.max(posX))
    
    if ylim_global is not None:
        y_lim_plot = ylim_global
    else:
        y_lim_plot = (np.min(posY), np.max(posY))
    
    if zlim_global is not None:
        z_lim_plot = zlim_global
    else:
        z_lim_plot = (np.min(posZ), np.max(posZ))
    
    # Use global maximum dimensions if provided (for consistent figure sizes AND axis scales)
    if dx_max_global is not None and dy_max_global is not None and dz_max_global is not None:
        dx = dx_max_global
        dy = dy_max_global
        dz = dz_max_global
        print(f"Using GLOBAL dimensions for consistent plot sizes AND scales:")
        print(f"  dx={dx:.4f}m, dy={dy:.4f}m, dz={dz:.4f}m")
        print(f"  (Actual data ranges: dx={dx_actual:.4f}m, dy={dy_actual:.4f}m, dz={dz_actual:.4f}m)")
        
        # Also show axis limits if they are global
        if xlim_global is not None and ylim_global is not None and zlim_global is not None:
            print(f"Axis limits (GLOBAL):")
            print(f"  X: {xlim_global[0]:.4f} to {xlim_global[1]:.4f} m")
            print(f"  Y: {ylim_global[0]:.4f} to {ylim_global[1]:.4f} m")
            print(f"  Z: {zlim_global[0]:.4f} to {zlim_global[1]:.4f} m")
    else:
        dx = dx_actual
        dy = dy_actual
        dz = dz_actual
        print(f"Using per-file dimensions (not global):")
        print(f"  dx={dx:.4f}m, dy={dy:.4f}m, dz={dz:.4f}m")
    
    # Normalize dimensions to maintain consistent scaling across plots
    # Use the minimum dimension as reference (scale to 1.0)
    min_dim = min(dx, dy, dz)
    if min_dim > 0:
        dx_mm = dx / min_dim
        dy_mm = dy / min_dim
        dz_mm = dz / min_dim
    else:
        dx_mm = dy_mm = dz_mm = 1.0
    
    print(f"Dimensions - X: {dx:.4f}m, Y: {dy:.4f}m, Z: {dz:.4f}m")
    print(f"Relative scale - X: {dx_mm:.2f}, Y: {dy_mm:.2f}, Z: {dz_mm:.2f}\n")
    
    # Normalize magnitude values
    normF = np.sqrt(Fx**2 + Fy**2 + Fz**2)
    normT = np.sqrt(Tx**2 + Ty**2 + Tz**2)
    
    # Generate 8 individual plots matching Force_extractor_assembly.py
    plots_to_generate = [
        ("Fx.png", Fx, "Fx [N]", "Fx per magnet"),
        ("Fy.png", Fy, "Fy [N]", "Fy per magnet"),
        ("Fz.png", Fz, "Fz [N]", "Fz per magnet"),
        ("NormF.png", normF, "|F| [N]", "NormF per magnet"),
        ("Tx.png", Tx, "Tx [N*m]", "Tx per magnet"),
        ("Ty.png", Ty, "Ty [N*m]", "Ty per magnet"),
        ("Tz.png", Tz, "Tz [N*m]", "Tz per magnet"),
        ("NormT.png", normT, "|T| [N*m]", "NormT per magnet"),
    ]
    
    for filename, component_data, label, title in plots_to_generate:
        output_path = os.path.join(output_dir, filename)
        
        # Extract metric name from filename (Fx.png -> fx, NormF.png -> normf, etc.)
        # NORMALIZE TO LOWERCASE FOR CONSISTENT DICT LOOKUP
        metric_name = filename.replace(".png", "").lower()  # Fx.png -> "fx", NormF.png -> "normf"
        
        # Get colorbar range for this metric if available
        cbar_vmin = None
        cbar_vmax = None
        if metric_name in colorbar_ranges:
            cbar_vmin, cbar_vmax = colorbar_ranges[metric_name]
        
        print(f"Generating {filename}...")
        plot_component_separate(
            posX, posY, posZ, magnet_num, component_data,
            label, title, output_path,
            xlim_global=x_lim_plot,
            ylim_global=y_lim_plot,
            zlim_global=z_lim_plot,
            vertical_axis=vertical_axis,
            dx_mm=dx_mm,
            dy_mm=dy_mm,
            dz_mm=dz_mm,
            colorbar_vmin=cbar_vmin,
            colorbar_vmax=cbar_vmax
        )
        print(f"  OK: Saved to {output_path}")
    
    print(f"\n{'='*60}")
    print("Plot extraction complete!")
    print(f"{'='*60}\n")


if __name__ == '__main__':
    main()
