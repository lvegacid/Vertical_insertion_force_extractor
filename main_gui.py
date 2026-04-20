# -*- coding: utf-8 -*-
"""
Parametric Sweep Viewer

Visualize parametric force extraction results organized in step subfolders.
Based on Assembly_viewer_gui.py architecture.
"""

import sys
import os
import re
import json
import subprocess
from pathlib import Path
import pandas as pd
import numpy as np

from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QLabel, QPushButton, QGraphicsView, QGraphicsScene,
    QGraphicsPixmapItem, QFileDialog, QMessageBox, QSpinBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QInputDialog
)
from PyQt5.QtGui import QPixmap, QImage, QColor
from PyQt5.QtCore import Qt


# =========================================================
# CONFIG
# =========================================================

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(_SCRIPT_DIR, "parametric_config.json")

DEFAULT_LAST_FOLDER = os.path.expanduser("~")


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return {"last_folder": DEFAULT_LAST_FOLDER}
    return {"last_folder": DEFAULT_LAST_FOLDER}


def save_config(config):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def natural_sort(items):
    """Sort items using natural sorting (1, 2, 10 instead of 1, 10, 2)."""
    def natural_key(text):
        return [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', text)]
    return sorted(items, key=natural_key)


# Metric mapping: GUI names to table column names
METRIC_MAPPING = {
    "Fx": "Fx_sum",
    "Fy": "Fy_sum",
    "Fz": "Fz_sum",
    "Tx": "Tx_sum",
    "Ty": "Ty_sum",
    "Tz": "Tz_sum",
    "normF": "normF",
    "normT": "normT",
}

def get_table_column_name(gui_metric):
    """Map GUI metric name to table column name."""
    return METRIC_MAPPING.get(gui_metric, gui_metric)


def compute_global_colorbar_ranges(parent_folder):
    """
    Compute global vmin/vmax for each metric across all parametric steps.
    Returns dict: {metric: (vmin, vmax), ...}
    """
    ranges = {}
    components = ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]
    
    for gui_component in components:
        col_name = get_table_column_name(gui_component)
        all_values = []
        
        try:
            for item in os.listdir(parent_folder):
                item_path = os.path.join(parent_folder, item)
                if not os.path.isdir(item_path):
                    continue
                
                # Look for ring summary table (not the raw .txt file)
                table_path = os.path.join(item_path, f"{item}_TableForceTorqueSum_perRing.txt")
                if not os.path.exists(table_path):
                    continue
                
                try:
                    df = pd.read_csv(table_path, sep="\t")
                    if col_name in df.columns:
                        col_data = pd.to_numeric(df[col_name], errors='coerce')
                        all_values.extend(col_data.dropna().values)
                except:
                    continue
        except:
            pass
        
        if all_values:
            if gui_component in ["normF", "normT"]:
                # Magnitude: vmin=0, vmax=max
                ranges[gui_component] = (0.0, float(np.max(np.abs(all_values))))
            else:
                # Component: symmetric range
                abs_max = float(np.max(np.abs(all_values)))
                ranges[gui_component] = (-abs_max, abs_max)
        else:
            ranges[gui_component] = (0.0, 1.0)
    
    return ranges


def detect_moving_ring(parent_folder):
    """
    Detect inserting ring by comparing magnet positions between first and last steps.
    Uses 3D coordinates to identify position changes.
    Returns ring number with largest total displacement, or None.
    """
    try:
        subfolders = natural_sort([
            os.path.join(parent_folder, item)
            for item in os.listdir(parent_folder)
            if os.path.isdir(os.path.join(parent_folder, item))
        ])
        
        if len(subfolders) < 2:
            return None
        
        # Load first and last step data
        ring_data_first = {}  # {ring_num: {"pos": [x,y,z], "magnets": [indices]}}
        ring_data_last = {}
        
        for step_type, subfolder in [("first", subfolders[0]), ("last", subfolders[-1])]:
            try:
                txt_files = [f for f in os.listdir(subfolder) if f.endswith('.txt') and '_Table' not in f]
                if not txt_files:
                    continue
                
                txt_path = os.path.join(subfolder, txt_files[0])
                data = pd.read_csv(txt_path, sep='\t', skipinitialspace=True)
                
                if data.shape[1] < 10:
                    continue
                
                # Extract 3D positions
                posX = data.iloc[:, 7].values
                posY = data.iloc[:, 8].values
                posZ = data.iloc[:, 9].values
                
                # Group magnets by X position (ring identification) using tolerance 1e-9
                tol = 1e-9
                posX_round = np.round(posX / tol) * tol
                unique_X = np.unique(posX_round)
                ring_ids = np.array([np.where(unique_X == xi)[0][0] + 1 for xi in posX_round])
                
                # Calculate mean 3D position per ring
                ring_data = ring_data_first if step_type == "first" else ring_data_last
                for ring_num in np.unique(ring_ids):
                    mask = ring_ids == ring_num
                    mean_x = np.mean(posX[mask])
                    mean_y = np.mean(posY[mask])
                    mean_z = np.mean(posZ[mask])
                    ring_data[ring_num] = np.array([mean_x, mean_y, mean_z])
            except:
                continue
        
        # Find ring with largest displacement
        if not ring_data_first or not ring_data_last:
            return None
        
        max_displacement = 0
        inserting_ring = None
        
        for ring_num in ring_data_first.keys():
            if ring_num in ring_data_last:
                pos_first = ring_data_first[ring_num]
                pos_last = ring_data_last[ring_num]
                displacement = np.linalg.norm(pos_last - pos_first)
                
                if displacement > max_displacement:
                    max_displacement = displacement
                    inserting_ring = ring_num
        
        return inserting_ring
    except:
        return None


def compute_global_limits(parent_folder):
    """
    Compute global vmin/vmax for each metric by scanning all .txt files.
    Returns dict: {metric: (vmin, vmax), ...}
    """
    components = ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]
    limits = {}
    
    try:
        subfolders = [
            os.path.join(parent_folder, item)
            for item in os.listdir(parent_folder)
            if os.path.isdir(os.path.join(parent_folder, item))
        ]
        
        for comp in components:
            comp_min = float('inf')
            comp_max = float('-inf')
            
            for subfolder in subfolders:
                try:
                    txt_files = [f for f in os.listdir(subfolder) if f.endswith('.txt') and '_Table' not in f]
                    if not txt_files:
                        continue
                    
                    txt_path = os.path.join(subfolder, txt_files[0])
                    data = pd.read_csv(txt_path, sep='\t', skipinitialspace=True)
                    
                    if data.shape[1] < 10:
                        continue
                    
                    # Extract force columns (1-6)
                    Fx = pd.to_numeric(data.iloc[:, 1], errors='coerce')
                    Fy = pd.to_numeric(data.iloc[:, 2], errors='coerce')
                    Fz = pd.to_numeric(data.iloc[:, 3], errors='coerce')
                    Tx = pd.to_numeric(data.iloc[:, 4], errors='coerce')
                    Ty = pd.to_numeric(data.iloc[:, 5], errors='coerce')
                    Tz = pd.to_numeric(data.iloc[:, 6], errors='coerce')
                    
                    # Compute magnitudes if needed
                    if comp == "normF":
                        values = np.sqrt(Fx**2 + Fy**2 + Fz**2)
                    elif comp == "normT":
                        values = np.sqrt(Tx**2 + Ty**2 + Tz**2)
                    elif comp == "Fx":
                        values = Fx
                    elif comp == "Fy":
                        values = Fy
                    elif comp == "Fz":
                        values = Fz
                    elif comp == "Tx":
                        values = Tx
                    elif comp == "Ty":
                        values = Ty
                    elif comp == "Tz":
                        values = Tz
                    else:
                        continue
                    
                    valid = values.dropna() if hasattr(values, 'dropna') else values[~np.isnan(values)]
                    if len(valid) > 0:
                        comp_min = min(comp_min, float(np.min(valid)))
                        comp_max = max(comp_max, float(np.max(valid)))
                
                except:
                    continue
            
            if comp_min != float('inf') and comp_max != float('-inf'):
                limits[comp] = (comp_min, comp_max)
            else:
                limits[comp] = (0.0, 1.0)
        
        return limits
    
    except Exception as e:
        print(f"Error computing global limits: {e}")
        return {comp: (0.0, 1.0) for comp in components}


def compute_global_colorbar_limits(parent_folder):
    """
    Compute global colorbar limits by scanning ALL .txt files (per-cube extrema).
    Like Force_extractor_assembly.py: finds max|value| for each component.
    Returns dict: {metric: (vmin, vmax), ...}
    """
    components = ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]
    limits = {comp: 0.0 for comp in components}  # Track max absolute value per component
    
    try:
        subfolders = [
            os.path.join(parent_folder, item)
            for item in os.listdir(parent_folder)
            if os.path.isdir(os.path.join(parent_folder, item))
        ]
        
        # Scan all .txt files to find global per-cube extrema
        for subfolder in subfolders:
            try:
                txt_files = [f for f in os.listdir(subfolder) if f.endswith('.txt') and '_Table' not in f]
                if not txt_files:
                    continue
                
                txt_path = os.path.join(subfolder, txt_files[0])
                data = pd.read_csv(txt_path, sep='\t', skipinitialspace=True)
                
                if data.shape[1] < 10:
                    continue
                
                # Extract force columns
                Fx = pd.to_numeric(data.iloc[:, 1], errors='coerce').values
                Fy = pd.to_numeric(data.iloc[:, 2], errors='coerce').values
                Fz = pd.to_numeric(data.iloc[:, 3], errors='coerce').values
                Tx = pd.to_numeric(data.iloc[:, 4], errors='coerce').values
                Ty = pd.to_numeric(data.iloc[:, 5], errors='coerce').values
                Tz = pd.to_numeric(data.iloc[:, 6], errors='coerce').values
                
                normF = np.sqrt(Fx**2 + Fy**2 + Fz**2)
                normT = np.sqrt(Tx**2 + Ty**2 + Tz**2)
                
                # Update global max absolute values
                limits["Fx"] = max(limits["Fx"], np.nanmax(np.abs(Fx)))
                limits["Fy"] = max(limits["Fy"], np.nanmax(np.abs(Fy)))
                limits["Fz"] = max(limits["Fz"], np.nanmax(np.abs(Fz)))
                limits["Tx"] = max(limits["Tx"], np.nanmax(np.abs(Tx)))
                limits["Ty"] = max(limits["Ty"], np.nanmax(np.abs(Ty)))
                limits["Tz"] = max(limits["Tz"], np.nanmax(np.abs(Tz)))
                limits["normF"] = max(limits["normF"], np.nanmax(normF))
                limits["normT"] = max(limits["normT"], np.nanmax(normT))
                
            except Exception as e:
                print(f"Warning: Could not read {subfolder}: {e}")
                continue
        
        # Convert to (vmin, vmax) tuples
        result = {}
        for comp in components:
            max_val = limits[comp]
            if comp in ["normF", "normT"]:
                result[comp] = (0.0, max_val)
            else:
                result[comp] = (-max_val, max_val)
        
        return result
    
    except Exception as e:
        print(f"Error computing global colorbar limits: {e}")
        return {comp: (0.0, 1.0) for comp in components}


# =========================================================
# HELPER FUNCTIONS: Ring summaries and worst cases
# =========================================================

def generate_ring_summary_table(txt_filepath, output_path):
    """
    Generate ring summary table from exported parametric .txt file.
    Includes per-ring sums AND per-ring cube extrema for each metric.
    Uses pandas for robust reading.
    """
    try:
        # Read using pandas for better robustness
        data = pd.read_csv(txt_filepath, sep='\t', skipinitialspace=True)
        
        # Extract force columns
        Fx = pd.to_numeric(data.iloc[:, 1], errors='coerce').values
        Fy = pd.to_numeric(data.iloc[:, 2], errors='coerce').values
        Fz = pd.to_numeric(data.iloc[:, 3], errors='coerce').values
        Tx = pd.to_numeric(data.iloc[:, 4], errors='coerce').values
        Ty = pd.to_numeric(data.iloc[:, 5], errors='coerce').values
        Tz = pd.to_numeric(data.iloc[:, 6], errors='coerce').values
        x = pd.to_numeric(data.iloc[:, 7], errors='coerce').values
        
        # Compute magnitudes
        normF = np.sqrt(Fx**2 + Fy**2 + Fz**2)
        normT = np.sqrt(Tx**2 + Ty**2 + Tz**2)
        
        # Group by X coordinate (ring identification)
        tol = 1e-6
        x_round = np.round(x / tol) * tol
        unique_x = np.unique(x_round)
        ring = np.array([np.where(unique_x == xi)[0][0] + 1 for xi in x_round])
        
        with open(output_path, "w", encoding="utf-8") as f:
            # Header with sums and cube extrema
            f.write("Ring\tFx_sum\tFy_sum\tFz_sum\tnormF\tTx_sum\tTy_sum\tTz_sum\tnormT\t")
            f.write("Fx_cube_max\tFx_cube_min\tFy_cube_max\tFy_cube_min\tFz_cube_max\tFz_cube_min\t")
            f.write("normF_cube_max\tnormF_cube_min\tTx_cube_max\tTx_cube_min\tTy_cube_max\tTy_cube_min\t")
            f.write("Tz_cube_max\tTz_cube_min\tnormT_cube_max\tnormT_cube_min\n")
            
            for r in np.unique(ring):
                idx = ring == r
                
                # Sums
                Fx_r = np.nansum(Fx[idx])
                Fy_r = np.nansum(Fy[idx])
                Fz_r = np.nansum(Fz[idx])
                Tx_r = np.nansum(Tx[idx])
                Ty_r = np.nansum(Ty[idx])
                Tz_r = np.nansum(Tz[idx])
                normF_r = np.sqrt(Fx_r**2 + Fy_r**2 + Fz_r**2)
                normT_r = np.sqrt(Tx_r**2 + Ty_r**2 + Tz_r**2)
                
                # Cube extrema (use nanmax/nanmin to skip NaN values)
                Fx_max = np.nanmax(Fx[idx]) if np.any(~np.isnan(Fx[idx])) else 0.0
                Fx_min = np.nanmin(Fx[idx]) if np.any(~np.isnan(Fx[idx])) else 0.0
                Fy_max = np.nanmax(Fy[idx]) if np.any(~np.isnan(Fy[idx])) else 0.0
                Fy_min = np.nanmin(Fy[idx]) if np.any(~np.isnan(Fy[idx])) else 0.0
                Fz_max = np.nanmax(Fz[idx]) if np.any(~np.isnan(Fz[idx])) else 0.0
                Fz_min = np.nanmin(Fz[idx]) if np.any(~np.isnan(Fz[idx])) else 0.0
                normF_max = np.nanmax(normF[idx]) if np.any(~np.isnan(normF[idx])) else 0.0
                normF_min = np.nanmin(normF[idx]) if np.any(~np.isnan(normF[idx])) else 0.0
                Tx_max = np.nanmax(Tx[idx]) if np.any(~np.isnan(Tx[idx])) else 0.0
                Tx_min = np.nanmin(Tx[idx]) if np.any(~np.isnan(Tx[idx])) else 0.0
                Ty_max = np.nanmax(Ty[idx]) if np.any(~np.isnan(Ty[idx])) else 0.0
                Ty_min = np.nanmin(Ty[idx]) if np.any(~np.isnan(Ty[idx])) else 0.0
                Tz_max = np.nanmax(Tz[idx]) if np.any(~np.isnan(Tz[idx])) else 0.0
                Tz_min = np.nanmin(Tz[idx]) if np.any(~np.isnan(Tz[idx])) else 0.0
                normT_max = np.nanmax(normT[idx]) if np.any(~np.isnan(normT[idx])) else 0.0
                normT_min = np.nanmin(normT[idx]) if np.any(~np.isnan(normT[idx])) else 0.0
                
                row_str = f"{int(r)}\t{Fx_r:.6g}\t{Fy_r:.6g}\t{Fz_r:.6g}\t{normF_r:.6g}\t{Tx_r:.6g}\t{Ty_r:.6g}\t{Tz_r:.6g}\t{normT_r:.6g}\t"
                row_str += f"{Fx_max:.6g}\t{Fx_min:.6g}\t{Fy_max:.6g}\t{Fy_min:.6g}\t{Fz_max:.6g}\t{Fz_min:.6g}\t"
                row_str += f"{normF_max:.6g}\t{normF_min:.6g}\t{Tx_max:.6g}\t{Tx_min:.6g}\t{Ty_max:.6g}\t{Ty_min:.6g}\t"
                row_str += f"{Tz_max:.6g}\t{Tz_min:.6g}\t{normT_max:.6g}\t{normT_min:.6g}\n"
                f.write(row_str)
        
        return True
    except Exception as e:
        print(f"Error generating ring summary: {e}")
        return False


def generate_global_worst_cases(parent_folder):
    """
    Extract global min/max for each component from ring summary tables.
    Table format:
        Ring | Fx_sum | Fy_sum | Fz_sum | normF | Tx_sum | Ty_sum | Tz_sum | normT |
        Fx_cube_max | Fx_cube_min | Fy_cube_max | Fy_cube_min | Fz_cube_max | Fz_cube_min |
        normF_cube_max | normF_cube_min | Tx_cube_max | Tx_cube_min | Ty_cube_max | Ty_cube_min |
        Tz_cube_max | Tz_cube_min | normT_cube_max | normT_cube_min
    """
    try:
        components = ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]
        
        # Column indices in table (0-indexed)
        col_idx = {
            "Fx_sum": 1,
            "Fy_sum": 2,
            "Fz_sum": 3,
            "normF_sum": 4,
            "Tx_sum": 5,
            "Ty_sum": 6,
            "Tz_sum": 7,
            "normT_sum": 8,
            "Fx_cube_max": 9,
            "Fx_cube_min": 10,
            "Fy_cube_max": 11,
            "Fy_cube_min": 12,
            "Fz_cube_max": 13,
            "Fz_cube_min": 14,
            "normF_cube_max": 15,
            "normF_cube_min": 16,
            "Tx_cube_max": 17,
            "Tx_cube_min": 18,
            "Ty_cube_max": 19,
            "Ty_cube_min": 20,
            "Tz_cube_max": 21,
            "Tz_cube_min": 22,
            "normT_cube_max": 23,
            "normT_cube_min": 24,
        }
        
        # Global tracking: for each component, track (step, ring, min_val, max_val)
        worst_cases = {}
        for comp in components:
            worst_cases[comp] = {
                "per_ring_min": {"value": np.inf, "step": "", "ring": 0},
                "per_ring_max": {"value": -np.inf, "step": "", "ring": 0},
                "per_cube_min": {"value": np.inf, "step": "", "ring": 0},
                "per_cube_max": {"value": -np.inf, "step": "", "ring": 0},
            }
        
        # Scan all steps
        step_items = sorted([item for item in os.listdir(parent_folder) 
                     if os.path.isdir(os.path.join(parent_folder, item))])
        
        print(f"[Worst Cases Global] Encontrados {len(step_items)} steps")
        
        for step_name in step_items:
            step_path = os.path.join(parent_folder, step_name)
            
            # Read ring summary table
            table_path = os.path.join(step_path, f"{step_name}_TableForceTorqueSum_perRing.txt")
            
            if not os.path.exists(table_path):
                print(f"  [SKIP] No existe tabla ring: {table_path}")
                continue
            
            print(f"  [PROCESANDO] {step_name}")
            
            try:
                # Read ring summary table
                df_ring = pd.read_csv(table_path, sep="\t", decimal=",")
                
                # Process each ring
                for ring_idx, row in df_ring.iterrows():
                    ring_num = int(row.iloc[0])  # First column is ring number
                    
                    # Process each component
                    for comp in components:
                        # Get per-ring value (sum columns)
                        if comp == "Fx":
                            ring_val = abs(float(row.iloc[col_idx["Fx_sum"]]))
                            cube_max = float(row.iloc[col_idx["Fx_cube_max"]])
                            cube_min = float(row.iloc[col_idx["Fx_cube_min"]])
                        elif comp == "Fy":
                            ring_val = abs(float(row.iloc[col_idx["Fy_sum"]]))
                            cube_max = float(row.iloc[col_idx["Fy_cube_max"]])
                            cube_min = float(row.iloc[col_idx["Fy_cube_min"]])
                        elif comp == "Fz":
                            ring_val = abs(float(row.iloc[col_idx["Fz_sum"]]))
                            cube_max = float(row.iloc[col_idx["Fz_cube_max"]])
                            cube_min = float(row.iloc[col_idx["Fz_cube_min"]])
                        elif comp == "Tx":
                            ring_val = abs(float(row.iloc[col_idx["Tx_sum"]]))
                            cube_max = float(row.iloc[col_idx["Tx_cube_max"]])
                            cube_min = float(row.iloc[col_idx["Tx_cube_min"]])
                        elif comp == "Ty":
                            ring_val = abs(float(row.iloc[col_idx["Ty_sum"]]))
                            cube_max = float(row.iloc[col_idx["Ty_cube_max"]])
                            cube_min = float(row.iloc[col_idx["Ty_cube_min"]])
                        elif comp == "Tz":
                            ring_val = abs(float(row.iloc[col_idx["Tz_sum"]]))
                            cube_max = float(row.iloc[col_idx["Tz_cube_max"]])
                            cube_min = float(row.iloc[col_idx["Tz_cube_min"]])
                        elif comp == "normF":
                            ring_val = abs(float(row.iloc[col_idx["normF_sum"]]))
                            cube_max = float(row.iloc[col_idx["normF_cube_max"]])
                            cube_min = float(row.iloc[col_idx["normF_cube_min"]])
                        elif comp == "normT":
                            ring_val = abs(float(row.iloc[col_idx["normT_sum"]]))
                            cube_max = float(row.iloc[col_idx["normT_cube_max"]])
                            cube_min = float(row.iloc[col_idx["normT_cube_min"]])
                        
                        # Update per-ring extrema
                        if ring_val < worst_cases[comp]["per_ring_min"]["value"]:
                            worst_cases[comp]["per_ring_min"]["value"] = ring_val
                            worst_cases[comp]["per_ring_min"]["step"] = step_name
                            worst_cases[comp]["per_ring_min"]["ring"] = ring_num
                        if ring_val > worst_cases[comp]["per_ring_max"]["value"]:
                            worst_cases[comp]["per_ring_max"]["value"] = ring_val
                            worst_cases[comp]["per_ring_max"]["step"] = step_name
                            worst_cases[comp]["per_ring_max"]["ring"] = ring_num
                        
                        # Update per-cube extrema (considering both max and min from table)
                        if cube_min < worst_cases[comp]["per_cube_min"]["value"]:
                            worst_cases[comp]["per_cube_min"]["value"] = cube_min
                            worst_cases[comp]["per_cube_min"]["step"] = step_name
                            worst_cases[comp]["per_cube_min"]["ring"] = ring_num
                        if cube_max > worst_cases[comp]["per_cube_max"]["value"]:
                            worst_cases[comp]["per_cube_max"]["value"] = cube_max
                            worst_cases[comp]["per_cube_max"]["step"] = step_name
                            worst_cases[comp]["per_cube_max"]["ring"] = ring_num
            
            except Exception as e:
                print(f"    Error processing {step_name}: {e}")
                import traceback
                traceback.print_exc()
                continue
        
        # Write output table
        worst_results = []
        for comp in components:
            worst_results.append({
                "comp": comp,
                "per_ring_min_step": worst_cases[comp]["per_ring_min"]["step"],
                "per_ring_min_ring": worst_cases[comp]["per_ring_min"]["ring"],
                "per_ring_min_val": worst_cases[comp]["per_ring_min"]["value"],
                "per_ring_max_step": worst_cases[comp]["per_ring_max"]["step"],
                "per_ring_max_ring": worst_cases[comp]["per_ring_max"]["ring"],
                "per_ring_max_val": worst_cases[comp]["per_ring_max"]["value"],
                "per_cube_min_step": worst_cases[comp]["per_cube_min"]["step"],
                "per_cube_min_ring": worst_cases[comp]["per_cube_min"]["ring"],
                "per_cube_min_val": worst_cases[comp]["per_cube_min"]["value"],
                "per_cube_max_step": worst_cases[comp]["per_cube_max"]["step"],
                "per_cube_max_ring": worst_cases[comp]["per_cube_max"]["ring"],
                "per_cube_max_val": worst_cases[comp]["per_cube_max"]["value"],
            })
            
            print(f"\n  {comp}:")
            print(f"    Per-Ring: min={worst_cases[comp]['per_ring_min']['value']:.6g} (step={worst_cases[comp]['per_ring_min']['step']}, ring={worst_cases[comp]['per_ring_min']['ring']}), max={worst_cases[comp]['per_ring_max']['value']:.6g} (step={worst_cases[comp]['per_ring_max']['step']}, ring={worst_cases[comp]['per_ring_max']['ring']})")
            print(f"    Per-Cube: min={worst_cases[comp]['per_cube_min']['value']:.6g} (step={worst_cases[comp]['per_cube_min']['step']}, ring={worst_cases[comp]['per_cube_min']['ring']}), max={worst_cases[comp]['per_cube_max']['value']:.6g} (step={worst_cases[comp]['per_cube_max']['step']}, ring={worst_cases[comp]['per_cube_max']['ring']})")
        
        # Write output
        output_path = os.path.join(parent_folder, "Worst_casesglobal.txt")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("Component\tStep_PerRing\tRing\tMin_PerRing\tMax_PerRing\tStep_PerCube\tRing\tMin_PerCube\tMax_PerCube\n")
            for row in worst_results:
                f.write(f"{row['comp']}\t{row['per_ring_max_step']}\t{row['per_ring_max_ring']}\t{row['per_ring_min_val']:.6g}\t{row['per_ring_max_val']:.6g}\t{row['per_cube_max_step']}\t{row['per_cube_max_ring']}\t{row['per_cube_min_val']:.6g}\t{row['per_cube_max_val']:.6g}\n")
        
        print(f"\n✓ Tabla global guardada en: {output_path}")
        return True
    except Exception as e:
        print(f"ERROR generando worst cases: {e}")
        import traceback
        traceback.print_exc()
        return False


# =========================================================
# IMAGE VIEWER WITH ZOOM
# =========================================================

class ImageViewer(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)

    def wheelEvent(self, event):
        zoom_factor = 1.15 if event.angleDelta().y() > 0 else 0.85
        self.scale(zoom_factor, zoom_factor)

    def load_image(self, image_path):
        """Load and display image."""
        if not os.path.exists(image_path):
            return False
        
        pixmap = QPixmap(image_path)
        if pixmap.isNull():
            return False
        
        scene = QGraphicsScene(self)
        item = QGraphicsPixmapItem(pixmap)
        scene.addItem(item)
        self.setScene(scene)
        self.fitInView(scene.itemsBoundingRect(), Qt.KeepAspectRatio)
        return True


# =========================================================
# MAIN VIEWER
# =========================================================

class ParametricSweepViewer(QWidget):

    def __init__(self):
        super().__init__()
        
        self.setWindowTitle("Parametric Sweep Viewer")
        self.resize(1800, 900)
        
        self.config = load_config()
        self.parent_folder = None
        self.step_folders = []
        self.current_step_idx = 0
        self.moving_ring = None  # Ring that changes position across steps
        self.global_limits = {}  # Global vmin/vmax for each metric (computed once per folder)
        
        self.init_ui()

    def init_ui(self):
        """Initialize user interface."""
        main_layout = QVBoxLayout()
        self.setLayout(main_layout)
        
        # ===== Control Panel =====
        control_layout = QHBoxLayout()
        control_layout.setContentsMargins(10, 10, 10, 10)
        
        # Folder selection
        self.folder_button = QPushButton("Select Parametric Folder")
        self.folder_button.clicked.connect(self.select_folder)
        self.folder_label = QLabel("No folder selected")
        
        control_layout.addWidget(QLabel("Folder:"))
        control_layout.addWidget(self.folder_button)
        control_layout.addWidget(self.folder_label)
        control_layout.addStretch()
        
        main_layout.addLayout(control_layout)
        
        # ===== Step Navigation =====
        nav_layout = QHBoxLayout()
        nav_layout.setContentsMargins(10, 5, 10, 5)
        
        # Previous button
        self.prev_button = QPushButton("← Previous")
        self.prev_button.clicked.connect(self.prev_step)
        
        # Step dropdown / spin box
        nav_layout.addWidget(QLabel("Step:"))
        self.step_combo = QComboBox()
        self.step_combo.currentIndexChanged.connect(self.on_step_changed)
        nav_layout.addWidget(self.step_combo)
        
        # Next button
        self.next_button = QPushButton("Next →")
        self.next_button.clicked.connect(self.next_step)
        
        nav_layout.addWidget(self.prev_button)
        nav_layout.addWidget(self.next_button)
        nav_layout.addStretch()
        
        main_layout.addLayout(nav_layout)
        
        # ===== Plot Type Selection =====
        plot_layout = QHBoxLayout()
        plot_layout.setContentsMargins(10, 5, 10, 5)
        
        plot_layout.addWidget(QLabel("Plot Type:"))
        
        self.plot_combo = QComboBox()
        self.plot_types = {
            "Fx": "Fx.png",
            "Fy": "Fy.png",
            "Fz": "Fz.png",
            "Tx": "Tx.png",
            "Ty": "Ty.png",
            "Tz": "Tz.png",
            "NormF": "NormF.png",
            "NormT": "NormT.png",
        }
        self.plot_combo.addItems(self.plot_types.keys())
        self.plot_combo.currentTextChanged.connect(self.on_plot_changed)
        
        plot_layout.addWidget(self.plot_combo)
        plot_layout.addStretch()
        
        # Refresh button
        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.load_current_image)
        plot_layout.addWidget(refresh_button)
        
        # Extract plots button
        extract_button = QPushButton("Extract plots from .txt files")
        extract_button.clicked.connect(self.extract_all_plots)
        plot_layout.addWidget(extract_button)
        
        main_layout.addLayout(plot_layout)
        
        # ===== Worst Case Finder =====
        worst_layout = QHBoxLayout()
        worst_layout.setContentsMargins(10, 5, 10, 5)
        
        worst_layout.addWidget(QLabel("Find Worst Case:"))
        
        self.worst_scope = QComboBox()
        self.worst_scope.addItems(["Global", "Inserting"])
        worst_layout.addWidget(QLabel("Scope:"))
        worst_layout.addWidget(self.worst_scope)
        
        self.worst_metric = QComboBox()
        self.worst_metric.addItems(["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"])
        worst_layout.addWidget(QLabel("Metric:"))
        worst_layout.addWidget(self.worst_metric)
        
        find_worst_button = QPushButton("Find Worst Case")
        find_worst_button.clicked.connect(self.find_worst_case)
        worst_layout.addWidget(find_worst_button)
        
        # Generate Worst Cases Summary button
        summary_button = QPushButton("Generate Worst Cases Summary")
        summary_button.clicked.connect(self.generate_worst_cases_summary)
        worst_layout.addWidget(summary_button)
        
        worst_layout.addStretch()
        main_layout.addLayout(worst_layout)
        
        # ===== Image Viewer =====
        self.viewer = ImageViewer()
        main_layout.addWidget(self.viewer)
        
        # ===== Table =====
        self.table = QTableWidget()
        main_layout.addWidget(self.table)
        
        # ===== Status Bar =====
        self.status_label = QLabel("Ready")
        main_layout.addWidget(self.status_label)

    def select_folder(self):
        """Select parent folder containing parametric step subfolders."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Parametric Sweep Folder",
            self.config.get("last_folder", DEFAULT_LAST_FOLDER)
        )
        
        if folder:
            # Normalize path to use consistent slashes on Windows
            self.parent_folder = os.path.normpath(folder)
            self.config["last_folder"] = folder
            save_config(self.config)
            self.load_steps()

    def load_steps(self):
        """Load all step subfolders from parent folder."""
        if not self.parent_folder:
            return
        
        # List all subdirectories
        subfolders = []
        try:
            for item in os.listdir(self.parent_folder):
                item_path = os.path.join(self.parent_folder, item)
                if os.path.isdir(item_path):
                    subfolders.append(item)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to read folder: {e}")
            return
        
        if not subfolders:
            QMessageBox.warning(self, "Warning", "No subfolders found in selected directory.")
            self.step_folders = []
            self.step_combo.clear()
            return
        
        # Sort naturally
        self.step_folders = natural_sort(subfolders)
        
        # Detect moving ring from first vs last step
        self.moving_ring = detect_moving_ring(self.parent_folder)
        
        # Global colorbar limits will be computed during extraction (compute_global_colorbar_limits)
        # Position limits will be computed in extract_all_plots
        self.global_limits = {}
        
        # Update combo box
        self.step_combo.blockSignals(True)
        self.step_combo.clear()
        self.step_combo.addItems(self.step_folders)
        self.step_combo.blockSignals(False)
        
        # Update label
        self.folder_label.setText(os.path.basename(self.parent_folder))
        
        # Load first step
        self.current_step_idx = 0
        self.step_combo.setCurrentIndex(0)
        self.load_current_image()
        
        self.status_label.setText(f"Loaded {len(self.step_folders)} steps")

    def on_step_changed(self, idx):
        """Handle step selection change."""
        if 0 <= idx < len(self.step_folders):
            self.current_step_idx = idx
            step_path = self.step_folders[idx]
            step_name = os.path.basename(step_path)
            self.update_table(step_path, step_name)
            self.load_current_image()

    def on_plot_changed(self):
        """Handle plot type change."""
        self.load_current_image()

    def update_table(self, step_path, step_name):
        """Load and display table with forces/torques for current step."""
        table_path = os.path.join(
            step_path,
            f"{step_name}_TableForceTorqueSum_perRing.txt"
        )
        
        if not os.path.exists(table_path):
            self.table.setRowCount(0)
            self.table.setColumnCount(0)
            return
        
        try:
            # Load table data
            df = pd.read_csv(table_path, sep="\t", decimal=",")
            df_display = df.copy()
            
            # Add final summary row with per-component totals
            sum_row = {}
            for col in df_display.columns:
                if col == "Ring":
                    sum_row[col] = "Sum"
                else:
                    numeric_col = pd.to_numeric(df_display[col], errors='coerce')
                    sum_row[col] = numeric_col.sum()
            
            df_display = pd.concat([df_display, pd.DataFrame([sum_row])], ignore_index=True)
            
            # Set table dimensions
            self.table.setRowCount(len(df_display))
            self.table.setColumnCount(len(df_display.columns))
            self.table.setHorizontalHeaderLabels(df_display.columns)
            
            # Populate table
            for i in range(len(df_display)):
                for j in range(len(df_display.columns)):
                    value = df_display.iloc[i, j]
                    if i == len(df_display) - 1 and j > 0:
                        item = QTableWidgetItem(f"{float(value):.6g}")
                    else:
                        item = QTableWidgetItem(str(value))
                    
                    # Style the sum row
                    if i == len(df_display) - 1:
                        item.setBackground(QColor(230, 230, 230))
                    
                    self.table.setItem(i, j, item)
            
            # Adjust column widths
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            
            # Highlight maximum value in each column (excluding sum row)
            for col in range(1, len(df.columns)):
                col_values = pd.to_numeric(df.iloc[:, col], errors='coerce')
                max_val = col_values.abs().max()
                
                for row in range(len(df)):
                    value = pd.to_numeric(df.iloc[row, col], errors='coerce')
                    if abs(value) == max_val:
                        self.table.item(row, col).setBackground(QColor(255, 100, 100))
            
            # Highlight moving ring row (gray background + bold + italic)
            if self.moving_ring is not None:
                for row in range(len(df)):
                    ring_val = df.iloc[row, 0]  # Ring column
                    try:
                        if int(ring_val) == self.moving_ring:
                            for col in range(len(df_display.columns)):
                                item = self.table.item(row, col)
                                if item:
                                    # Check if this cell is already red (max value)
                                    current_bg = item.background().color()
                                    is_red = current_bg.red() > 200 and current_bg.green() < 150
                                    
                                    if not is_red:
                                        item.setBackground(QColor(200, 200, 200))
                                    
                                    font = item.font()
                                    font.setBold(True)
                                    font.setItalic(True)
                                    item.setFont(font)
                    except:
                        pass
        
        except Exception as e:
            print(f"Error loading table: {e}")
            self.table.setRowCount(0)
            self.table.setColumnCount(0)

    def find_worst_case(self):
        """Find worst case across all steps for selected metric."""
        if not self.parent_folder:
            QMessageBox.warning(self, "Warning", "No folder selected.")
            return
        
        scope = self.worst_scope.currentText()
        metric = self.worst_metric.currentText()
        col_name = get_table_column_name(metric)
        
        worst_step = None
        worst_value = 0.0
        
        if scope == "Global":
            # Search all rings, all steps
            worst_file = os.path.join(self.parent_folder, "WorstCases_Global.txt")
            
            if not os.path.exists(worst_file):
                QMessageBox.warning(self, "Warning", f"WorstCases_Global.txt not found in:\n{self.parent_folder}")
                return
            
            try:
                df = pd.read_csv(worst_file, sep="\t")
                row = df[df["Component"] == metric]
                
                if row.empty:
                    QMessageBox.warning(self, "Warning", f"Metric '{metric}' not found in worst cases.")
                    return
                
                worst_step = row.iloc[0]["Step"]
                worst_value = row.iloc[0]["Value"]
                
                if pd.isna(worst_step) or worst_step == "":
                    QMessageBox.warning(self, "Warning", f"No data found for metric '{metric}'.")
                    return
            
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Error reading worst cases: {e}")
                return
        
        elif scope == "Inserting":
            # Search only the moving ring across all steps
            if self.moving_ring is None:
                QMessageBox.warning(self, "Warning", "Could not detect moving ring for Inserting scope.")
                return
            
            try:
                for item in os.listdir(self.parent_folder):
                    item_path = os.path.join(self.parent_folder, item)
                    if not os.path.isdir(item_path):
                        continue
                    
                    table_path = os.path.join(item_path, f"{item}_TableForceTorqueSum_perRing.txt")
                    if not os.path.exists(table_path):
                        continue
                    
                    try:
                        df = pd.read_csv(table_path, sep="\t")
                        
                        if col_name not in df.columns:
                            continue
                        
                        # Filter only the moving ring
                        ring_data = df[df.iloc[:, 0] == self.moving_ring]
                        
                        if ring_data.empty:
                            continue
                        
                        value = abs(float(ring_data.iloc[0][col_name]))
                        
                        if value > worst_value:
                            worst_value = value
                            worst_step = item
                    except:
                        continue
                
                if worst_step is None:
                    QMessageBox.warning(self, "Warning", f"No data found for moving ring {self.moving_ring} and metric '{metric}'.")
                    return
            
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Error searching Inserting scope: {e}")
                return
        
        # Set current step
        try:
            self.step_combo.setCurrentText(worst_step)
        except:
            QMessageBox.warning(self, "Warning", f"Could not find step '{worst_step}' in list.")
            return
        
        # Update table
        step_path = os.path.join(self.parent_folder, worst_step)
        self.update_table(step_path, worst_step)
        
        # Map metric to plot type name (normF -> NormF, etc.)
        plot_name = metric.replace("norm", "Norm")  # normF -> NormF, normT -> NormT
        self.plot_combo.setCurrentText(plot_name)
        self.load_current_image()
        
        # Show result
        scope_str = "Global" if scope == "Global" else f"Inserting (Ring {self.moving_ring})"
        QMessageBox.information(
            self,
            "Worst Case Found",
            f"Worst {metric} ({scope_str}): Step {worst_step}\nValue: {worst_value:.6g}"
        )

    def generate_worst_cases_summary(self):
        """
        Generate a summary table of worst cases by reading all *_TableForceTorqueSum_perRing.txt files.
        For each component, extract:
        - {comp}_cube_min_min_value: minimum value (can be negative for forces/torques)
        - {comp}_cube_max_max_value: maximum value (can be negative for forces/torques)
        
        Important: For Fx, Fy, Fz, Tx, Ty, Tz we keep actual min/max values (including negatives).
        For normF, normT we use 0 to max since they're magnitudes.
        """
        if not self.parent_folder:
            QMessageBox.warning(self, "Warning", "No folder selected.")
            return
        
        try:
            self.status_label.setText("Generating worst cases summary...")
            
            metrics = ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]
            
            # Track global extrema for each metric
            global_extrema = {}
            for metric in metrics:
                global_extrema[metric] = {
                    "cube_min_min": np.inf,      # min of all {metric}_cube_min (actual min, can be negative)
                    "cube_max_max": -np.inf,    # max of all {metric}_cube_max (actual max, can be negative)
                }
            
            # Scan all step folders
            step_folders = sorted([item for item in os.listdir(self.parent_folder)
                                  if os.path.isdir(os.path.join(self.parent_folder, item))])
            
            print(f"\n[Worst Cases Summary] Procesando {len(step_folders)} steps...")
            
            for step_name in step_folders:
                step_path = os.path.join(self.parent_folder, step_name)
                table_path = os.path.join(step_path, f"{step_name}_TableForceTorqueSum_perRing.txt")
                
                if not os.path.exists(table_path):
                    continue
                
                try:
                    # Read table with decimal comma handling
                    df = pd.read_csv(table_path, sep="\t", decimal=",")
                    
                    print(f"  Leyendo: {step_name}")
                    
                    # Process each row (ring)
                    for ring_idx, row in df.iterrows():
                        # For each metric, extract cube_min and cube_max values
                        for metric in metrics:
                            cube_min_col = f"{metric}_cube_min"
                            cube_max_col = f"{metric}_cube_max"
                            
                            try:
                                if cube_min_col in df.columns:
                                    val = float(row[cube_min_col])
                                    if np.isfinite(val):
                                        # Keep actual values (negative or positive)
                                        global_extrema[metric]["cube_min_min"] = min(global_extrema[metric]["cube_min_min"], val)
                                
                                if cube_max_col in df.columns:
                                    val = float(row[cube_max_col])
                                    if np.isfinite(val):
                                        # Keep actual values (negative or positive)
                                        global_extrema[metric]["cube_max_max"] = max(global_extrema[metric]["cube_max_max"], val)
                            except:
                                pass
                
                except Exception as e:
                    print(f"  ⚠ Error leyendo {step_name}: {e}")
                    continue
            
            # Create output table with clean column structure
            # Columns: {metric}_cube_min_min_value, {metric}_cube_max_max_value
            headers = []
            values = []
            
            for metric in metrics:
                # Min of all cube_min values (actual minimum, can be negative)
                headers.append(f"{metric}_cube_min_min_value")
                min_val = global_extrema[metric]["cube_min_min"]
                values.append(f"{min_val:.6g}" if np.isfinite(min_val) else "0")
                
                # Max of all cube_max values (actual maximum, can be negative)
                headers.append(f"{metric}_cube_max_max_value")
                max_val = global_extrema[metric]["cube_max_max"]
                values.append(f"{max_val:.6g}" if np.isfinite(max_val) else "0")
            
            # Create DataFrame and save
            df_summary = pd.DataFrame([values], columns=headers)
            output_path = os.path.join(self.parent_folder, "Worst_Cases_Summary.txt")
            df_summary.to_csv(output_path, sep="\t", index=False, encoding='utf-8')
            
            print(f"\n✓ Resumen guardado en: {output_path}")
            print(f"  Columnas: {headers[:4]}...")
            
            # Print the summary content
            print("\n✓ Worst Cases Summary content:")
            for header, value in zip(headers, values):
                print(f"  {header}: {value}")
            
            self.status_label.setText(f"✓ Worst cases summary generated")
            QMessageBox.information(self, "Success", 
                f"Worst cases summary generated successfully!\n\nSaved to:\n{output_path}")
            
        except Exception as e:
            print(f"Error generating summary: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Error", f"Error generating worst cases summary:\n{e}")

    def load_current_image(self):
        """Load image for current step and plot type."""
        if not self.step_folders or self.current_step_idx >= len(self.step_folders):
            self.status_label.setText("No image to display")
            return
        
        step_name = self.step_folders[self.current_step_idx]
        step_path = os.path.join(self.parent_folder, step_name)
        
        plot_type = self.plot_combo.currentText()
        image_filename = self.plot_types.get(plot_type, "Forces.png")
        image_path = os.path.join(step_path, image_filename)
        
        if self.viewer.load_image(image_path):
            self.status_label.setText(f"Step: {step_name} | Plot: {plot_type}")
        else:
            self.status_label.setText(f"Image not found: {image_filename}")
        
        # Load table data
        self.update_table(step_path, step_name)

    def prev_step(self):
        """Go to previous step."""
        if self.step_folders:
            new_idx = (self.current_step_idx - 1) % len(self.step_folders)
            self.step_combo.setCurrentIndex(new_idx)

    def next_step(self):
        """Go to next step."""
        if self.step_folders:
            new_idx = (self.current_step_idx + 1) % len(self.step_folders)
            self.step_combo.setCurrentIndex(new_idx)

    def debug_print_summary_file(self):
        """
        DEBUG: Print the full content of Worst_Cases_Summary.txt for inspection.
        """
        summary_path = os.path.join(self.parent_folder, "Worst_Cases_Summary.txt")
        
        if not os.path.exists(summary_path):
            print(f"❌ Summary file not found: {summary_path}")
            return
        
        try:
            df = pd.read_csv(summary_path, sep="\t", decimal=",")
            
            print("\n" + "="*100)
            print("DEBUG: WORST_CASES_SUMMARY.TXT CONTENT")
            print("="*100)
            print(f"Shape: {df.shape}")
            print(f"\nFirst 20 columns:")
            print(df.iloc[:, :20].to_string())
            print(f"\nRemaining columns ({len(df.columns) - 20}):")
            for i, col in enumerate(df.columns[20:], start=21):
                print(f"  Col {i}: {col}")
            print("="*100 + "\n")
        
        except Exception as e:
            print(f"Error reading summary file: {e}")
            import traceback
            traceback.print_exc()

    def load_global_limits_from_summary(self):
        """
        Load global min/max limits from Worst_Cases_Summary.txt file.
        
        The summary file contains per-component statistics:
        - {comp}_cube_min_min_value: Actual minimum value (can be negative for forces/torques)
        - {comp}_cube_max_max_value: Actual maximum value (can be negative for forces/torques)
        
        Returns:
            dict: {component: (vmin, vmax), ...} with global limits for plotting
            
        Returns None if file doesn't exist.
        """
        summary_path = os.path.join(self.parent_folder, "Worst_Cases_Summary.txt")
        
        if not os.path.exists(summary_path):
            print("\n" + "="*70)
            print("❌ Global worst cases table not found.")
            print("   Please run: 'Generate Worst Cases Summary'")
            print(f"   Expected path: {summary_path}")
            print("="*70 + "\n")
            return None
        
        print(f"\n✓ Loading global limits from: {summary_path}")
        
        try:
            # Read the summary table
            df = pd.read_csv(summary_path, sep="\t")
            
            print(f"  Summary shape: {df.shape}")
            print(f"  First 10 columns: {list(df.columns[:10])}")
            
            global_limits = {}
            metrics = ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]
            
            for metric in metrics:
                # Columns: {metric}_cube_min_min_value (actual min) and {metric}_cube_max_max_value (actual max)
                cube_min_col = f"{metric}_cube_min_min_value"
                cube_max_col = f"{metric}_cube_max_max_value"
                
                vmin = np.inf
                vmax = -np.inf
                found_cols = []
                
                try:
                    if cube_min_col in df.columns:
                        val = float(df[cube_min_col].iloc[0])
                        if np.isfinite(val):
                            vmin = val  # Keep actual minimum (can be negative)
                            found_cols.append(cube_min_col)
                    
                    if cube_max_col in df.columns:
                        val = float(df[cube_max_col].iloc[0])
                        if np.isfinite(val):
                            vmax = val  # Keep actual maximum (can be negative)
                            found_cols.append(cube_max_col)
                    
                    if np.isfinite(vmin) and np.isfinite(vmax):
                        # Use actual min/max values (not symmetric)
                        global_limits[metric] = (vmin, vmax)
                        print(f"  ✓ {metric}: ({vmin:.6g}, {vmax:.6g}) [from {', '.join(found_cols)}]")
                    else:
                        print(f"  ⚠ {metric}: No valid data found, will use auto-scale")
                        global_limits[metric] = None
                
                except Exception as e:
                    print(f"  ⚠ {metric}: Error parsing ({e}), will use auto-scale")
                    global_limits[metric] = None
            
            print("="*70)
            return global_limits
            
        except Exception as e:
            print(f"❌ Error reading summary table: {e}")
            import traceback
            traceback.print_exc()
            raise

    def extract_all_plots(self):
        """Extract plots from all subfolders using plot_parametric_forces.py.
        
        Workflow:
        1. Load global limits from Worst_Cases_Summary.txt (REQUIRED)
        2. PASS 1: Generate/update summary tables for all subfolders
        3. Compute global colorbar limits from cube extrema in tables
        4. PASS 2: Extract plots using global limits
        5. Generate worst cases
        """
        if not self.parent_folder:
            QMessageBox.warning(self, "Warning", "No folder selected. Please select a parametric sweep folder first.")
            return
        
        # ===== LOAD GLOBAL LIMITS FROM SUMMARY TABLE =====
        print("\n[EXTRACT PLOTS] Loading global worst cases summary...")
        global_limits = self.load_global_limits_from_summary()
        
        if global_limits is None:
            QMessageBox.critical(
                self,
                "Error",
                "❌ Global worst cases table not found.\n\n"
                "Please run: 'Generate Worst Cases Summary' first.\n\n"
                "This table contains the global min/max values for all components "
                "that will be used to scale all plots uniformly."
            )
            return
        
        # Ask user for vertical axis orientation
        axis_choice, ok = QInputDialog.getItem(
            self,
            "Select Vertical Axis",
            "Which axis should be vertical in the 3D plots?\n(This affects only the visualization)",
            ["X (horizontal left-right)", "Y (horizontal front-back)", "Z (vertical up-down)"],
            current=2,  # Default to Z
            editable=False
        )
        
        if not ok:
            return
        
        # Extract axis letter from choice
        vertical_axis = axis_choice.split()[0]  # 'X', 'Y', or 'Z'
        
        # Check if plot_parametric_forces.py exists
        script_path = os.path.normpath(os.path.join(_SCRIPT_DIR, "plot_parametric_forces.py"))
        if not os.path.exists(script_path):
            QMessageBox.critical(self, "Error", f"plot_parametric_forces.py not found at:\n{script_path}")
            return
        
        # Get all subfolders
        subfolders = []
        try:
            for item in os.listdir(self.parent_folder):
                item_path = os.path.normpath(os.path.join(self.parent_folder, item))
                if os.path.isdir(item_path):
                    subfolders.append(item_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to read folder: {e}")
            return
        
        if not subfolders:
            QMessageBox.warning(self, "Warning", "No subfolders found.")
            return
        
        # ===== PASS 1: Generate summary tables for ALL subfolders first =====
        self.status_label.setText("PASS 1: Generating summary tables...")
        QApplication.processEvents()
        
        for subfolder in natural_sort(subfolders):
            try:
                txt_files = [f for f in os.listdir(subfolder) if f.endswith('.txt') and '_Table' not in f]
                if not txt_files:
                    continue
                
                txt_path = os.path.join(subfolder, txt_files[0])
                base_name = os.path.basename(subfolder)
                table_output = os.path.join(subfolder, f"{base_name}_TableForceTorqueSum_perRing.txt")
                generate_ring_summary_table(txt_path, table_output)
            except Exception as e:
                print(f"Warning: Could not generate summary table for {subfolder}: {e}")
                continue
        
        # ===== Calculate global position limits =====
        self.status_label.setText("Calculating global position limits and dimensions...")
        QApplication.processEvents()
        
        # These will hold the ABSOLUTE min/max positions of ALL magnets across ALL files
        xlim_global = [float('inf'), float('-inf')]
        ylim_global = [float('inf'), float('-inf')]
        zlim_global = [float('inf'), float('-inf')]
        
        # Track maximum dimensions across all files
        dx_max = 0.0
        dy_max = 0.0
        dz_max = 0.0
        
        print("\nScanning all files to find global magnet positions:")
        
        for subfolder in subfolders:
            try:
                txt_files = [f for f in os.listdir(subfolder) if f.endswith('.txt') and '_Table' not in f]
                if not txt_files:
                    continue
                
                filepath = os.path.join(subfolder, txt_files[0])
                data = pd.read_csv(filepath, sep='\t', skipinitialspace=True)
                
                if data.shape[1] < 10:
                    continue
                
                posX = pd.to_numeric(data.iloc[:, 7], errors='coerce').dropna().values
                posY = pd.to_numeric(data.iloc[:, 8], errors='coerce').dropna().values
                posZ = pd.to_numeric(data.iloc[:, 9], errors='coerce').dropna().values
                
                x_min, x_max = np.min(posX), np.max(posX)
                y_min, y_max = np.min(posY), np.max(posY)
                z_min, z_max = np.min(posZ), np.max(posZ)
                
                # Update global limits with ACTUAL magnet positions
                xlim_global[0] = min(xlim_global[0], x_min)
                xlim_global[1] = max(xlim_global[1], x_max)
                ylim_global[0] = min(ylim_global[0], y_min)
                ylim_global[1] = max(ylim_global[1], y_max)
                zlim_global[0] = min(zlim_global[0], z_min)
                zlim_global[1] = max(zlim_global[1], z_max)
                
                # Calculate dimensions for this file
                dx = x_max - x_min
                dy = y_max - y_min
                dz = z_max - z_min
                
                # Track maximum dimensions
                dx_max = max(dx_max, dx)
                dy_max = max(dy_max, dy)
                dz_max = max(dz_max, dz)
                
                folder_name = os.path.basename(subfolder)
                print(f"  {folder_name}: X=[{x_min:.4f}, {x_max:.4f}], Y=[{y_min:.4f}, {y_max:.4f}], Z=[{z_min:.4f}, {z_max:.4f}]")
            
            except Exception as e:
                print(f"Warning: Could not read {subfolder}: {e}")
                continue
        
        print(f"\nGlobal magnet positions across ALL files:")
        print(f"  X: [{xlim_global[0]:.4f}, {xlim_global[1]:.4f}] (range: {xlim_global[1] - xlim_global[0]:.4f}m)")
        print(f"  Y: [{ylim_global[0]:.4f}, {ylim_global[1]:.4f}] (range: {ylim_global[1] - ylim_global[0]:.4f}m)")
        print(f"  Z: [{zlim_global[0]:.4f}, {zlim_global[1]:.4f}] (range: {zlim_global[1] - zlim_global[0]:.4f}m)")
        print(f"\nGlobal maximum dimensions (for figure sizing):")
        print(f"  dx_max: {dx_max:.4f}m, dy_max: {dy_max:.4f}m, dz_max: {dz_max:.4f}m\n")
        
        # ===== Compute global colorbar limits from summary table =====
        self.status_label.setText("Computing global colorbar limits from worst cases summary...")
        QApplication.processEvents()
        
        # Use the global_limits directly from the summary file
        colorbar_ranges_cmd = {}
        
        for metric in ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]:
            if metric in global_limits and global_limits[metric] is not None:
                vmin, vmax = global_limits[metric]
                colorbar_ranges_cmd[metric] = (vmin, vmax)
            else:
                colorbar_ranges_cmd[metric] = None
        
        # Debug: print computed ranges
        print("\n" + "="*70)
        print("GLOBAL COLORBAR RANGES (from Worst_Cases_Summary.txt):")
        for metric in ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]:
            if colorbar_ranges_cmd[metric]:
                vmin, vmax = colorbar_ranges_cmd[metric]
                print(f"  {metric}: [{vmin:.6g}, {vmax:.6g}]")
            else:
                print(f"  {metric}: [auto-scale]")
        print("="*70 + "\n")
        
        # ===== PASS 2: Extract all plots using global limits =====
        skip_all = False
        overwrite_all = False
        first_extraction = True
        
        for subfolder in natural_sort(subfolders):
            # Check if plots already exist
            plots_exist = False
            for plot_name in self.plot_types.values():
                plot_path = os.path.join(subfolder, plot_name)
                if os.path.exists(plot_path):
                    plots_exist = True
                    break
            
            if plots_exist and not (skip_all or overwrite_all):
                folder_name = os.path.basename(subfolder)
                reply = QMessageBox.question(
                    self,
                    "Plots Already Exist",
                    f"Plots already exist in '{folder_name}'.\n\nDo you want to overwrite them?\n\n"
                    f"Click 'Yes' to overwrite, 'No' to skip, or 'Cancel' to skip all remaining.",
                    QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
                    QMessageBox.No
                )
                
                if reply == QMessageBox.Yes:
                    pass  # Continue to extract
                elif reply == QMessageBox.No:
                    skip_all = True
                    continue
                else:  # Cancel
                    return
            
            if skip_all and plots_exist:
                continue
            
            # Execute plot_parametric_forces.py for this subfolder with global limits
            try:
                self.status_label.setText(f"PASS 2: Extracting plots from {os.path.basename(subfolder)}...")
                QApplication.processEvents()
                
                subfolder_normalized = os.path.normpath(subfolder)
                
                cmd = [
                    sys.executable, script_path, subfolder_normalized, 
                    "--vertical-axis", vertical_axis,
                    "--dmax", str(dx_max), str(dy_max), str(dz_max),
                    "--xlim", str(xlim_global[0]), str(xlim_global[1]),
                    "--ylim", str(ylim_global[0]), str(ylim_global[1]),
                    "--zlim", str(zlim_global[0]), str(zlim_global[1])
                ]
                
                # Add global colorbar ranges from summary table (only if available)
                for metric in ["Fx", "Fy", "Fz", "Tx", "Ty", "Tz", "normF", "normT"]:
                    if metric in colorbar_ranges_cmd and colorbar_ranges_cmd[metric] is not None:
                        vmin, vmax = colorbar_ranges_cmd[metric]
                        param = "--colorbar-" + metric.lower()
                        cmd.extend([param, str(vmin), str(vmax)])
                        print(f"  {param} {vmin:.6g} {vmax:.6g}")
                    else:
                        print(f"  ⚠ {metric}: No colorbar limits available, will use auto-scale")
                
                # Debug: print command for first extraction
                if first_extraction:
                    print(f"\nFirst extraction command for {os.path.basename(subfolder)}:")
                    print(f"  Vertical axis: {vertical_axis}")
                    print(f"  Global dimensions (dmax): dx={dx_max:.4f}, dy={dy_max:.4f}, dz={dz_max:.4f}")
                    print(f"  Global axis limits:")
                    print(f"    X: {xlim_global[0]:.4f} to {xlim_global[1]:.4f}")
                    print(f"    Y: {ylim_global[0]:.4f} to {ylim_global[1]:.4f}")
                    print(f"    Z: {zlim_global[0]:.4f} to {zlim_global[1]:.4f}")
                    print(f"  Colorbar ranges:")
                    first_extraction = False
                
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=300  # 5 minutes timeout
                )
                
                if result.returncode != 0:
                    QMessageBox.warning(
                        self,
                        "Extraction Error",
                        f"Error extracting plots from {os.path.basename(subfolder)}:\n\n{result.stderr}"
                    )
                
            except subprocess.TimeoutExpired:
                QMessageBox.critical(self, "Error", f"Extraction timed out for {os.path.basename(subfolder)}")
                return
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to extract plots: {e}")
                return
        
        # Generate global worst cases file
        self.status_label.setText("Generating global worst cases file...")
        QApplication.processEvents()
        generate_global_worst_cases(self.parent_folder)
        
        # Refresh current view
        self.load_current_image()
        self.status_label.setText("Plot extraction completed successfully!")
        QMessageBox.information(self, "Success", "All plots and tables have been generated successfully!")


# =========================================================
# MAIN
# =========================================================

if __name__ == '__main__':
    app = QApplication(sys.argv)
    viewer = ParametricSweepViewer()
    viewer.show()
    sys.exit(app.exec_())
