import wave
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.widgets import Slider
from matplotlib.colors import LightSource
import rasterio
from rasterio.enums import Resampling
import os
from datetime import datetime
from dem_stitcher import stitch_dem
from pathlib import Path
from mpl_toolkits.axes_grid1.inset_locator import inset_axes
import imageio.v2 as imageio
import math
from dem_config import get_global_config, update_config

# Configuration now handled by dem_config.py

def calculate_bounding_box(center_lat, center_lon, size_km):
    """
    Calculate bounding box from centroid and size (km).
    Returns (north, south, east, west).
    """
    # km to degrees
    delta_lat = size_km / 111.0
    delta_lon = size_km / (111.0 * math.cos(math.radians(center_lat)))

    north = center_lat + delta_lat / 2.0
    south = center_lat - delta_lat / 2.0
    east = center_lon + delta_lon / 2.0
    west = center_lon - delta_lon / 2.0

    return north, south, east, west

def ease_sine_in_out(t: float) -> float:
    """Smooth easing function using sine curve."""
    return 0.5 * (1 - math.cos(math.pi * t))

def progress_for_frame(f, total_frames, eased=True):
    """Calculate progress (0..1) for a given frame with optional easing."""
    p = (f + 0.5) / max(1, total_frames)  # 0..1
    return ease_sine_in_out(p) if eased else p

def setup_project_directory(project_name, base_path="./projects/dem_wavetables"):
    """
    Create organized project directory structure.
    
    Parameters:
    project_name: str - name for the project
    base_path: str - base directory where all projects go
    
    Returns:
    dict - paths to different directories
    """
    # Environment override for the base path
    base_path = os.getenv("DEM_WT_BASE", base_path)
    
    # Create main project directory inside the base path
    base_dir = os.path.join(base_path, f"dem_wavetables_{project_name}")
    
    # Create subdirectories
    dirs = {
        'base': base_dir,
        'dem_data': os.path.join(base_dir, 'dem_data'),
        'wavetables': os.path.join(base_dir, 'wavetables'),
        'visualizations': os.path.join(base_dir, 'visualizations'),
        'metadata': os.path.join(base_dir, 'metadata')
    }
    
    # Create all directories
    for dir_path in dirs.values():
        os.makedirs(dir_path, exist_ok=True)
    
    print(f"Project directory created: {base_dir}")
    print("Structure:")
    for name, path in dirs.items():
        if name != 'base':
            print(f"  {name}: {path}")
    
    return dirs

def download_dem_data(north, south, east, west, project_dirs, location_name="location"):
    """
    Download DEM data using dem-stitcher.
    
    Parameters:
    north, south, east, west: float - bounding box coordinates in decimal degrees
    project_dirs: dict - project directory paths
    location_name: str - descriptive name for the location
    
    Returns:
    str - path to the downloaded DEM file
    """
    # Bounds sanity check
    assert north > south and east > west, "Bounding box must be N>S and E>W"
    
    # Create filename with timestamp and location
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = os.path.join(
        project_dirs['dem_data'], 
        f"{location_name}_{timestamp}.tif"
    )
    
    print(f"Downloading DEM data for {location_name}")
    print(f"Bounds: N{north}, S{south}, E{east}, W{west}")
    print("Using ALOS World 3D DEM (30m resolution)...")
    
    try:
        # Use dem-stitcher to download ALOS World 3D DEM (no authentication required)
        dem_array, dem_profile = stitch_dem(
            [west, south, east, north],  # bbox format: [min_lon, min_lat, max_lon, max_lat]
            dem_name='glo_30',           # Use ALOS World 3D DEM (30m, no auth required)
            dst_ellipsoidal_height=False,  # Convert to orthometric height
            dst_area_or_point='Area'     # Standard raster interpretation
        )
        
        # Update profile to ensure proper data type and scaling
        dem_profile.update({
            'dtype': 'float32',
            'compress': 'lzw',
            'tiled': True,
            'blockxsize': 512,
            'blockysize': 512
        })
        
        # Convert to float32 and handle any potential data issues
        dem_array_clean = dem_array.astype(np.float32)
        
        # Save as GeoTIFF
        with rasterio.open(output_file, 'w', **dem_profile) as dst:
            dst.write(dem_array_clean, 1)
        
        # Build overviews in r+ mode for better compatibility
        with rasterio.open(output_file, 'r+') as dst:
            dst.build_overviews([2, 4, 8, 16], Resampling.average)
            dst.update_tags(1, 
                STATISTICS_MINIMUM=str(np.nanmin(dem_array_clean)),
                STATISTICS_MAXIMUM=str(np.nanmax(dem_array_clean))
            )
        
        print(f"DEM data saved to: {output_file}")
        
        # Verify the output file with NaN-safe statistics
        with rasterio.open(output_file) as src:
            print(f"Output file shape: {src.shape}")
            print(f"Output file bounds: {src.bounds}")
            data = src.read(1)
            if src.nodata is not None:
                valid_data = data[data != src.nodata]
                valid_data = valid_data[~np.isnan(valid_data)]
            else:
                valid_data = data[~np.isnan(data)]
            if valid_data.size:
                print(f"Elevation range: {np.nanmin(valid_data):.1f}m to {np.nanmax(valid_data):.1f}m")
            else:
                print("Warning: No valid elevation data found")
        
        return output_file
        
    except Exception as e:
        print(f"Error downloading DEM: {e}")
        print("Available DEM options: 3dep, glo_30, glo_90, glo_90_missing, nasadem, srtm_v3")
        print("Check that dem-stitcher is installed correctly: pip install dem-stitcher")
        raise

def load_and_process_dem(dem_file):
    """
    Load DEM data and extract elevation profiles.
    
    Parameters:
    dem_file: str - path to the DEM file
    
    Returns:
    numpy.ndarray - 2D array of elevation data
    """
    with rasterio.open(dem_file) as dataset:
        # Read the elevation data
        elevation_data = dataset.read(1)
        
        print(f"DEM shape: {elevation_data.shape}")
        print(f"DEM bounds: {dataset.bounds}")
        print(f"Data type: {elevation_data.dtype}")
        
        # Handle nodata values - check multiple common nodata values
        nodata_value = dataset.nodata
        print(f"Nodata value from file: {nodata_value}")
        
        # Handle nodata values
        if nodata_value is not None:
            elevation_data = np.where(elevation_data == nodata_value, np.nan, elevation_data)
        
        # Also check for extremely large/small values that might be nodata
        elevation_data = np.where(elevation_data < -1000, np.nan, elevation_data)  # Below sea level limit
        elevation_data = np.where(elevation_data > 10000, np.nan, elevation_data)  # Above reasonable mountain height
        
        # Check for valid data
        valid_data = elevation_data[~np.isnan(elevation_data)]
        if len(valid_data) == 0:
            print("ERROR: No valid elevation data found!")
            print("This might be due to:")
            print("- All values are nodata")
            print("- Data is outside reasonable elevation range")
            print("- Wrong coordinate system or bounds")
            return None
        
        print(f"Valid elevation range: {np.nanmin(elevation_data):.1f}m to {np.nanmax(elevation_data):.1f}m")
        print(f"Valid pixels: {valid_data.size} / {elevation_data.size} ({100*valid_data.size/elevation_data.size:.1f}%)")
        
        # Better axes labeling with proper extent
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
        
        # Get georeferenced extent
        transform = dataset.transform
        width = dataset.width
        height = dataset.height
        # Compute extent from transform
        left, bottom = transform * (0, height)
        right, top = transform * (width, 0)
        extent = [left, right, bottom, top]
        
        # Original data visualization
        im1 = ax1.imshow(elevation_data, cmap='terrain', aspect='auto', extent=extent)
        ax1.set_title('DEM Data')
        ax1.set_xlabel('Longitude')
        ax1.set_ylabel('Latitude')
        plt.colorbar(im1, ax=ax1, label='Elevation (m)')
        
        # Hillshade visualization for better terrain visibility
        ls = LightSource(azdeg=315, altdeg=45)
        # Handle NaN values in hillshade with safety guard
        bg = np.nan_to_num(elevation_data, nan=(np.nanmedian(valid_data) if valid_data.size else 0.0))
        hillshade = ls.hillshade(bg, vert_exag=2)
        ax2.imshow(hillshade, cmap='gray', alpha=0.8, extent=extent)
        im2 = ax2.imshow(elevation_data, cmap='terrain', alpha=0.6, extent=extent)
        ax2.set_title('DEM with Hillshade')
        ax2.set_xlabel('Longitude')
        ax2.set_ylabel('Latitude')
        plt.colorbar(im2, ax=ax2, label='Elevation (m)')
        
        plt.tight_layout()
        preview_path = dem_file.replace('.tif', '_preview.png')
        plt.savefig(preview_path, dpi=150, bbox_inches='tight')
        plt.close()
        print(f"DEM preview saved as: {preview_path}")
    
    return elevation_data

def create_visualization_tiff(elevation_data, dem_file):
    """
    Create a visualization-friendly GeoTIFF that preserves georeferencing.
    """
    viz_tiff = dem_file.replace('.tif', '_visualization.tif')

    # Get georeferencing info from original file
    with rasterio.open(dem_file) as src:
        transform = src.transform
        crs = src.crs

    valid = elevation_data[~np.isnan(elevation_data)]
    if valid.size == 0:
        print("No valid data for visualization")
        return

    vmin, vmax = np.percentile(valid, [2, 98])
    denom = max(1e-12, (vmax - vmin))  # Add epsilon to avoid division by zero
    normalized = np.clip((elevation_data - vmin) / denom * 255.0, 0, 255)
    normalized = np.where(np.isnan(elevation_data), 0, normalized).astype(np.uint8)

    # Include transform and CRS for proper georeferencing
    viz_profile = {
        'driver': 'GTiff',
        'height': normalized.shape[0],
        'width': normalized.shape[1],
        'count': 1,
        'dtype': 'uint8',
        'compress': 'lzw',
        'transform': transform,
        'crs': crs
    }

    with rasterio.open(viz_tiff, 'w', **viz_profile) as dst:
        dst.write(normalized, 1)

    print(f"Visualization GeoTIFF saved as: {viz_tiff}")
    print(f"  - Values normalized from {vmin:.1f}m to {vmax:.1f}m")
    print(f"  - Preserves georeferencing for GIS viewers")

def create_wavetable_from_dem(elevation_data, num_waves=32, num_samples=2048,
                              direction='horizontal', normalize_method='percentile',
                              detrend='none'):
    """
    Create wavetable from DEM elevation data with improved normalization and detrend option.
    
    Parameters:
    elevation_data: numpy.ndarray - 2D elevation data
    num_waves: int - number of waveforms in the wavetable
    num_samples: int - samples per waveform
    direction: str - 'horizontal' or 'vertical' cross-sections
    normalize_method: str - 'global', 'individual', or 'percentile' normalization
    detrend: str - 'none' or 'mean' (subtract per-wave mean for better audio)
    
    Returns:
    numpy.ndarray - wavetable data shaped (num_waves, num_samples)
    """
    height, width = elevation_data.shape
    wavetable = np.zeros((num_waves, num_samples), dtype=np.float32)
    
    if direction == 'horizontal':
        # Take horizontal cross-sections (rows)
        section_indices = np.linspace(0, height-1, num_waves, dtype=int)
        sections = elevation_data[section_indices, :]
    else:
        # Take vertical cross-sections (columns)
        section_indices = np.linspace(0, width-1, num_waves, dtype=int)
        sections = elevation_data[:, section_indices].T
    
    # Process each cross-section
    for i, section in enumerate(sections):
        # Remove NaN values
        valid_data = section[~np.isnan(section)]
        
        if valid_data.size == 0:
            # If no valid data, create silence
            continue
        
        # Resample to desired number of samples
        if valid_data.size > 1:
            x_old = np.linspace(0, 1, valid_data.size, dtype=np.float32)
            x_new = np.linspace(0, 1, num_samples, dtype=np.float32)
            resampled = np.interp(x_new, x_old, valid_data).astype(np.float32)
        else:
            # If only one sample, repeat it
            resampled = np.full(num_samples, float(valid_data[0]), dtype=np.float32)
        
        # Add detrend option for better audio
        if detrend == 'mean':
            resampled -= np.mean(resampled)
        
        wavetable[i, :] = resampled
    
    # Improved normalization with epsilon guard
    eps = 1e-12
    if normalize_method == 'global':
        # Normalize all waveforms to the same global range
        global_min = np.nanmin(wavetable)
        global_max = np.nanmax(wavetable)
        if abs(global_max - global_min) > eps:
            wavetable = 2.0 * (wavetable - global_min) / (global_max - global_min) - 1.0
        else:
            wavetable.fill(0.0)
    elif normalize_method == 'percentile':
        # Percentile-based normalization: preserves terrain relationships while maximizing dynamic range
        # Calculate global percentiles across entire wavetable (all valid values)
        valid_values = wavetable[~np.isnan(wavetable)]
        if valid_values.size > 0:
            # Use 2nd and 98th percentiles to eliminate outliers while preserving terrain character
            p2 = np.percentile(valid_values, 2)
            p98 = np.percentile(valid_values, 98)
            
            if abs(p98 - p2) > eps:
                # Clip outliers to percentile range
                wavetable_clipped = np.clip(wavetable, p2, p98)
                # Normalize clipped data to [-1, 1] range
                wavetable = 2.0 * (wavetable_clipped - p2) / (p98 - p2) - 1.0
                # Center around zero to prevent DC offset and wave flipping
                wavetable_mean = np.nanmean(wavetable)
                wavetable -= wavetable_mean
            else:
                wavetable.fill(0.0)
        else:
            wavetable.fill(0.0)
    else:
        # Normalize each waveform individually
        for i in range(num_waves):
            wave_min = np.min(wavetable[i, :])
            wave_max = np.max(wavetable[i, :])
            if abs(wave_max - wave_min) > eps:
                wavetable[i, :] = 2.0 * (wavetable[i, :] - wave_min) / (wave_max - wave_min) - 1.0
            else:
                wavetable[i, :].fill(0.0)
    
    return wavetable

def save_wavetable_as_wav(wavetable, project_dirs, location_name, direction, 
                          normalize_method, sample_rate=48000):
    """
    Save wavetable as a WAV file with proper clipping to prevent overflow.
    
    Parameters:
    wavetable: numpy.ndarray - wavetable data
    project_dirs: dict - project directory paths
    location_name: str - location identifier
    direction: str - 'horizontal' or 'vertical'
    normalize_method: str - normalization method used
    sample_rate: int - sample rate for the WAV file
    
    Returns:
    str - path to saved file
    """
    num_waves, num_samples = wavetable.shape
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    filename = f"{location_name}_{direction}_{normalize_method}_{timestamp}.wav"
    filepath = os.path.join(project_dirs['wavetables'], filename)
    
    # Clip to [-1, 1] before converting to int16 to prevent overflow
    wt_clipped = np.clip(wavetable, -1.0, 1.0)
    int16_data = (wt_clipped * 32767.0).astype(np.int16, copy=False)
    
    # Create WAV file
    with wave.open(filepath, 'w') as f:
        f.setparams((1, 2, sample_rate, num_waves * num_samples, "NONE", "Uncompressed"))
        f.writeframes(int16_data.tobytes())
    
    print(f"Wavetable saved as: {filepath}")
    print(f"  - {num_waves} waveforms, {num_samples} samples each")
    print(f"  - Total duration: {(num_waves * num_samples) / sample_rate:.2f} seconds")
    return filepath

def visualize_wavetable(wavetable, project_dirs, location_name, direction, 
                       title="DEM Wavetable", show_plot=False):
    """
    Create an interactive visualization of the wavetable and save it.
    
    Parameters:
    wavetable: numpy.ndarray - wavetable data
    project_dirs: dict - project directory paths
    location_name: str - location identifier
    direction: str - 'horizontal' or 'vertical'
    title: str - title for the plot
    show_plot: bool - whether to show interactive plot (can block in batch mode)
    """
    num_waves, num_samples = wavetable.shape
    
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8))
    plt.subplots_adjust(left=0.1, bottom=0.25)
    
    # Plot all waveforms as a heatmap
    im = ax1.imshow(wavetable, aspect='auto', cmap='terrain', interpolation='bilinear')
    ax1.set_title(f'{title} - All Waveforms ({direction})')
    ax1.set_xlabel('Sample Index')
    ax1.set_ylabel('Waveform Index')
    plt.colorbar(im, ax=ax1, label='Normalized Elevation')
    
    # Plot individual waveform
    t = np.linspace(0, 1, num_samples)
    line, = ax2.plot(t, wavetable[0, :], 'b-', linewidth=2)
    ax2.set_title(f'{title} - Individual Waveform')
    ax2.set_xlabel('Time (0-1)')
    ax2.set_ylabel('Amplitude')
    ax2.grid(True, alpha=0.3)
    ax2.set_ylim(-1.1, 1.1)
    
    # Add slider
    ax_slider = plt.axes([0.1, 0.1, 0.8, 0.03])
    slider = Slider(ax_slider, 'Waveform', 0, num_waves-1, valinit=0, valstep=1)
    
    def update(val):
        idx = int(slider.val)
        line.set_ydata(wavetable[idx, :])
        ax2.set_title(f'{title} - Waveform {idx+1}/{num_waves}')
        fig.canvas.draw_idle()
    
    slider.on_changed(update)
    
    # Save the plot
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    plot_filename = f"{location_name}_{direction}_{timestamp}.png"
    plot_path = os.path.join(project_dirs['visualizations'], plot_filename)
    
    # Save static version (without slider)
    fig_static, (ax1_s, ax2_s) = plt.subplots(2, 1, figsize=(12, 8))
    
    im_s = ax1_s.imshow(wavetable, aspect='auto', cmap='terrain', interpolation='bilinear')
    ax1_s.set_title(f'{title} - All Waveforms ({direction})')
    ax1_s.set_xlabel('Sample Index')
    ax1_s.set_ylabel('Waveform Index')
    plt.colorbar(im_s, ax=ax1_s, label='Normalized Elevation')
    
    ax2_s.plot(t, wavetable[0, :], 'b-', linewidth=2, label='First waveform')
    ax2_s.plot(t, wavetable[num_waves//2, :], 'r-', linewidth=2, label='Middle waveform')
    ax2_s.plot(t, wavetable[-1, :], 'g-', linewidth=2, label='Last waveform')
    ax2_s.set_title(f'{title} - Sample Waveforms')
    ax2_s.set_xlabel('Time (0-1)')
    ax2_s.set_ylabel('Amplitude')
    ax2_s.grid(True, alpha=0.3)
    ax2_s.legend()
    ax2_s.set_ylim(-1.1, 1.1)
    
    plt.tight_layout()
    plt.savefig(plot_path, dpi=300, bbox_inches='tight')
    plt.close(fig_static)
    
    print(f"Visualization saved to: {plot_path}")
    
    # Optional plot display to avoid blocking in batch mode
    if show_plot:
        plt.show()
    else:
        plt.close(fig)


def render_frame_4k_dem(elevation_data, hillshade, width, height, frame_idx, out_dir,
                        direction, bar_pos):
    """Render 4K DEM-only frame with continuous red bar and enhanced lighting."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    
    # Enhanced lighting and color grading
    valid_elevations = elevation_data[~np.isnan(elevation_data)]
    if valid_elevations.size > 0:
        elev_min, elev_max = np.percentile(valid_elevations, [5, 95])
        terrain_range = elev_max - elev_min
        
        # Terrain-responsive colormap selection
        if terrain_range > 2000:  # High relief - mountain palette
            terrain_cmap = 'gist_earth'
            alpha_terrain = 0.7
        elif terrain_range < 500:  # Low relief - enhanced contrast
            terrain_cmap = 'plasma'
            alpha_terrain = 0.8
        else:  # Medium relief - standard enhanced
            terrain_cmap = 'terrain'
            alpha_terrain = 0.75
        
        # Enhanced contrast normalization
        terrain_normalized = np.clip((elevation_data - elev_min) / max(1e-12, elev_max - elev_min), 0, 1)
        terrain_enhanced = np.power(terrain_normalized, 0.8)  # Gamma correction for dramatic contrast
    else:
        terrain_cmap = 'terrain'
        alpha_terrain = 0.6
        terrain_enhanced = elevation_data
    
    fig = plt.figure(figsize=(38.4, 21.6), dpi=100)
    ax = fig.add_axes([0,0,1,1])
    ax.axis('off')
    
    # Enhanced layered rendering
    ax.imshow(hillshade, cmap='gray', alpha=0.9, extent=[0, width, height, 0])
    ax.imshow(terrain_enhanced, cmap=terrain_cmap, alpha=alpha_terrain, extent=[0, width, height, 0])
    
    # Enhanced scanning line with glow effect
    if direction == 'horizontal':
        ax.axhline(y=bar_pos, color='red', linewidth=4, alpha=0.9, antialiased=True)
        ax.axhline(y=bar_pos, color='white', linewidth=1.5, alpha=0.7, antialiased=True)  # Inner glow
        
        # Add elevation-responsive particles along the scanning line
        if valid_elevations.size > 0:
            # Extract elevation profile along the scanning line
            scan_row = int(np.clip(bar_pos, 0, height-1))
            elevation_profile = elevation_data[scan_row, :]
            
            # Create particles at intervals along the line
            particle_spacing = max(width // 40, 10)  # ~40 particles across width
            x_positions = np.arange(0, width, particle_spacing)
            
            for x_pos in x_positions:
                if x_pos < width:
                    elev = elevation_profile[int(x_pos)]
                    if not np.isnan(elev):
                        # Particle size and alpha based on elevation
                        normalized_elev = (elev - elev_min) / max(1e-12, elev_max - elev_min)
                        particle_size = 15 + normalized_elev * 25  # Size 15-40 based on elevation
                        particle_alpha = 0.3 + normalized_elev * 0.4  # Alpha 0.3-0.7
                        
                        # Color based on elevation (cool to warm)
                        if normalized_elev < 0.33:
                            particle_color = 'cyan'
                        elif normalized_elev < 0.66:
                            particle_color = 'yellow'
                        else:
                            particle_color = 'orange'
                        
                        ax.scatter(x_pos, bar_pos, s=particle_size, c=particle_color, 
                                 alpha=particle_alpha, edgecolors='white', linewidth=0.5)
    else:
        ax.axvline(x=bar_pos, color='red', linewidth=4, alpha=0.9, antialiased=True)
        ax.axvline(x=bar_pos, color='white', linewidth=1.5, alpha=0.7, antialiased=True)  # Inner glow
        
        # Add elevation-responsive particles along the scanning line
        if valid_elevations.size > 0:
            # Extract elevation profile along the scanning line
            scan_col = int(np.clip(bar_pos, 0, width-1))
            elevation_profile = elevation_data[:, scan_col]
            
            # Create particles at intervals along the line
            particle_spacing = max(height // 40, 10)  # ~40 particles across height
            y_positions = np.arange(0, height, particle_spacing)
            
            for y_pos in y_positions:
                if y_pos < height:
                    elev = elevation_profile[int(y_pos)]
                    if not np.isnan(elev):
                        # Particle size and alpha based on elevation
                        normalized_elev = (elev - elev_min) / max(1e-12, elev_max - elev_min)
                        particle_size = 15 + normalized_elev * 25  # Size 15-40 based on elevation
                        particle_alpha = 0.3 + normalized_elev * 0.4  # Alpha 0.3-0.7
                        
                        # Color based on elevation (cool to warm)
                        if normalized_elev < 0.33:
                            particle_color = 'cyan'
                        elif normalized_elev < 0.66:
                            particle_color = 'yellow'
                        else:
                            particle_color = 'orange'
                        
                        ax.scatter(bar_pos, y_pos, s=particle_size, c=particle_color, 
                                 alpha=particle_alpha, edgecolors='white', linewidth=0.5)
    
    out_path = out_dir / f"frame_{frame_idx:06d}.png"
    fig.savefig(out_path, dpi=100, bbox_inches=None, pad_inches=0)
    plt.close(fig)
    return str(out_path)

def render_frame_4k_dem_plus_wave(elevation_data, hillshade, width, height,
                                  blended_wave, frame_idx, out_dir, direction, bar_pos):
    """Render 4K DEM+waveform frame with continuous bar, blended waveform, and enhanced lighting."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    
    # Enhanced lighting and color grading (same as above)
    valid_elevations = elevation_data[~np.isnan(elevation_data)]
    if valid_elevations.size > 0:
        elev_min, elev_max = np.percentile(valid_elevations, [5, 95])
        terrain_range = elev_max - elev_min
        
        # Terrain-responsive colormap selection
        if terrain_range > 2000:  # High relief - mountain palette
            terrain_cmap = 'gist_earth'
            alpha_terrain = 0.7
        elif terrain_range < 500:  # Low relief - enhanced contrast
            terrain_cmap = 'plasma'
            alpha_terrain = 0.8
        else:  # Medium relief - standard enhanced
            terrain_cmap = 'terrain'
            alpha_terrain = 0.75
        
        # Enhanced contrast normalization
        terrain_normalized = np.clip((elevation_data - elev_min) / max(1e-12, elev_max - elev_min), 0, 1)
        terrain_enhanced = np.power(terrain_normalized, 0.8)  # Gamma correction for dramatic contrast
    else:
        terrain_cmap = 'terrain'
        alpha_terrain = 0.6
        terrain_enhanced = elevation_data
    
    fig = plt.figure(figsize=(38.4, 21.6), dpi=100)
    ax = fig.add_axes([0,0,1,1])
    ax.axis('off')
    
    # Enhanced layered rendering
    ax.imshow(hillshade, cmap='gray', alpha=0.9, extent=[0, width, height, 0])
    ax.imshow(terrain_enhanced, cmap=terrain_cmap, alpha=alpha_terrain, extent=[0, width, height, 0])
    
    # Enhanced scanning line with glow effect
    if direction == 'horizontal':
        ax.axhline(y=bar_pos, color='red', linewidth=4, alpha=0.9, antialiased=True)
        ax.axhline(y=bar_pos, color='white', linewidth=1.5, alpha=0.7, antialiased=True)  # Inner glow
    else:
        ax.axvline(x=bar_pos, color='red', linewidth=4, alpha=0.9, antialiased=True)
        ax.axvline(x=bar_pos, color='white', linewidth=1.5, alpha=0.7, antialiased=True)  # Inner glow

    # Enhanced waveform inset with better styling
    inset = inset_axes(ax, width="28%", height="22%", loc="lower left",
                       bbox_to_anchor=(0.02, 0.02, 1, 1),
                       bbox_transform=ax.transAxes, borderpad=0)
    inset.set_facecolor((0.1, 0.1, 0.1, 0.9))  # Dark background for contrast
    t = np.linspace(0, 1, blended_wave.shape[0])
    
    # Enhanced waveform styling
    inset.plot(t, blended_wave, color='cyan', linewidth=2.5, alpha=0.9, antialiased=True)
    inset.axhline(y=0, color='white', linewidth=0.8, alpha=0.5)  # Zero line
    inset.set_ylim(-1.1, 1.1)
    inset.set_xticks([])
    inset.set_yticks([])
    
    # Enhanced inset border
    for s in inset.spines.values():
        s.set_color('white')
        s.set_alpha(0.7)
        s.set_linewidth(1.5)

    out_path = out_dir / f"frame_{frame_idx:06d}.png"
    fig.savefig(out_path, dpi=100, bbox_inches=None, pad_inches=0)
    plt.close(fig)
    return str(out_path)

def frames_to_gif(frames_dir, out_gif, fps):
    """
    Build GIFs from the saved PNG frames (ordered by filename).
    
    Parameters:
    frames_dir: str - directory containing PNG frames
    out_gif: str - output GIF path
    fps: int - frames per second
    """
    files = sorted([f for f in os.listdir(frames_dir) if f.lower().endswith('.png')])
    if not files:
        print(f"No frames found in {frames_dir}")
        return
    
    duration = 1.0 / max(1, fps)
    print(f"Creating GIF from {len(files)} frames at {fps} fps...")
    
    with imageio.get_writer(out_gif, mode='I', duration=duration, loop=0) as writer:
        for i, f in enumerate(files):
            if i % max(1, len(files)//10) == 0:
                print(f"  Processing frame {i+1}/{len(files)} ({100*(i+1)/len(files):.1f}%)")
            writer.append_data(imageio.imread(os.path.join(frames_dir, f)))
    
    print(f"GIF written: {out_gif}")

def frames_to_mp4(frames_dir, out_mp4, fps):
    """
    Build MP4 from saved PNG frames (smaller and higher quality than GIF).
    
    Parameters:
    frames_dir: str - directory containing PNG frames
    out_mp4: str - output MP4 path
    fps: int - frames per second
    """
    try:
        import imageio_ffmpeg
    except ImportError:
        print("imageio-ffmpeg not installed. Skipping MP4 creation.")
        print("Install with: pip install imageio-ffmpeg")
        return
    
    files = sorted([f for f in os.listdir(frames_dir) if f.lower().endswith('.png')])
    if not files:
        print(f"No frames found in {frames_dir}")
        return
    
    print(f"Creating MP4 from {len(files)} frames at {fps} fps...")
    
    writer = imageio.get_writer(out_mp4, fps=fps, codec='libx264', quality=8)
    try:
        for i, f in enumerate(files):
            if i % max(1, len(files)//10) == 0:
                print(f"  Processing frame {i+1}/{len(files)} ({100*(i+1)/len(files):.1f}%)")
            writer.append_data(imageio.imread(os.path.join(frames_dir, f)))
    finally:
        writer.close()
    
    print(f"MP4 written: {out_mp4}")

def create_wavetable_animation(elevation_data, wavetable, project_dirs, location_name, direction, 
                               bpm=100, bars=4, fps=None):
    """Create 4K frame export with smooth continuous red bar and blended waveforms."""
    config = get_global_config()
    
    if fps is None:
        fps = config.animation.frame_fps
    os.makedirs(project_dirs['visualizations'], exist_ok=True)

    # FIX: use bpm (not bmp)
    total_time = (bars * 4 * 60) / bpm
    total_frames = int(total_time * fps)
    num_waves = wavetable.shape[0]
    height, width = elevation_data.shape

    print(f"Creating 4K frame export: {total_time:.1f}s at {fps} fps ({total_frames} frames)")

    if not config.animation.export_4k_frames:
        print("4K frame export disabled. Skipping frame rendering.")
        dem_dir = os.path.join(project_dirs['visualizations'], config.animation.frameset_name_dem)
        dem_wave_dir = os.path.join(project_dirs['visualizations'], config.animation.frameset_name_dem_wave)
        return (dem_dir, dem_wave_dir), []

    # Precompute hillshade once
    ls = LightSource(azdeg=315, altdeg=45)
    valid = elevation_data[~np.isnan(elevation_data)]
    bg = np.nan_to_num(elevation_data, nan=(np.nanmedian(valid) if valid.size else 0.0))
    hillshade = ls.hillshade(bg, vert_exag=2)

    dem_dir = os.path.join(project_dirs['visualizations'], config.animation.frameset_name_dem)
    dem_wave_dir = os.path.join(project_dirs['visualizations'], config.animation.frameset_name_dem_wave)
    os.makedirs(dem_dir, exist_ok=True)
    os.makedirs(dem_wave_dir, exist_ok=True)

    for f in range(total_frames):
        # eased 0..1 progress through the table
        p = progress_for_frame(f, total_frames, eased=True)

        # table-blend position
        pos = p * (num_waves - 1)
        i0 = int(np.floor(pos)) % num_waves
        i1 = (i0 + 1) % num_waves
        frac = float(pos - np.floor(pos))
        blended_wave = (1.0 - frac) * wavetable[i0] + frac * wavetable[i1]

        # continuous bar position in pixels
        bar_pos = p * ((height - 1) if direction == 'horizontal' else (width - 1))

        # render both 4K frames
        render_frame_4k_dem(elevation_data, hillshade, width, height, f, dem_dir, direction, bar_pos)
        render_frame_4k_dem_plus_wave(elevation_data, hillshade, width, height,
                                      blended_wave, f, dem_wave_dir, direction, bar_pos)

        if f % max(1, total_frames // 20) == 0:
            print(f"Rendered {f}/{total_frames} ({100*f/total_frames:.1f}%)")

    print(f"Frame export complete!\n  DEM only: {dem_dir}\n  DEM + waveform: {dem_wave_dir}")

    gif_paths = []
    if config.animation.save_gif_from_frames:
        print("\nAssembling GIFs from frames...")
        dem_gif = os.path.join(project_dirs['visualizations'], f"{location_name}_full_dem_4k.gif")
        dem_wave_gif = os.path.join(project_dirs['visualizations'], f"{location_name}_dem_plus_wave_4k.gif")
        frames_to_gif(dem_dir, dem_gif, fps)
        frames_to_gif(dem_wave_dir, dem_wave_gif, fps)
        gif_paths = [dem_gif, dem_wave_gif]

    if config.animation.save_mp4_from_frames:
        print("\nAssembling MP4s from frames...")
        dem_mp4 = os.path.join(project_dirs['visualizations'], f"{location_name}_full_dem_4k.mp4")
        dem_wave_mp4 = os.path.join(project_dirs['visualizations'], f"{location_name}_dem_plus_wave_4k.mp4")
        frames_to_mp4(dem_dir, dem_mp4, fps)
        frames_to_mp4(dem_wave_dir, dem_wave_mp4, fps)
        if not gif_paths:  # If no GIFs, track MP4s instead
            gif_paths = [dem_mp4, dem_wave_mp4]

    # RETURN BOTH DIRECTORIES
    return (dem_dir, dem_wave_dir), gif_paths

def main():
    """
    Main function for DEM to wavetable conversion.
    """
    print("DEM to Wavetable Converter v3.0 - 4K Frame Export Edition")
    print("=" * 60)
    
    # Initialize and customize configuration
    config = get_global_config()
    
    #Custom configuration
    update_config(
    # Project settings
    project_name="California",
    location_name="yosemite_valley",
    base_path="./projects/california_wavetables",
    
    # Geographic settings
    center_lat=37.7749,      # Yosemite Valley
    center_lon=-119.5733,
    bounding_box_size_km=25.0,
    dem_source='glo_30',
    
    # Wavetable generation settings
    wavetable_direction="horizontal",   # east-west profiles
    wavetable_normalize="percentile",   # percentile normalization
    num_waves=256,                      # more waves for detail
    num_samples=2048,                   # standard Serum size
    
    # Animation and export settings
    animation_fps=60,       # higher frame rate
    export_4k=True,         # enable 4K export
    save_gif=False,         # disable GIF (large files)
    save_mp4=True,          # enable MP4 (better compression)
    bpm=120,                # faster tempo
    bars=8                  # longer animation
    )
    
    # Optional: Override defaults for this run (uncomment and modify as needed)
    # update_config(
    #     project_name="YourProject",
    #     location_name="your_location",
    #     center_lat=40.0,
    #     center_lon=-100.0,
    #     bounding_box_size_km=20.0,
    #     wavetable_direction="horizontal"
    # )

    # Calculate bounding box using configuration
    north, south, east, west = config.geographic.get_bounding_box()
    
    # Print configuration summary
    print(f"\nConfiguration:")
    config.print_summary()
    
    # Set up project directory
    project_dirs = setup_project_directory(config.project.name, config.project.base_path)
    
    # Download DEM data
    print("\nDownloading DEM data...")
    dem_file = download_dem_data(north, south, east, west, project_dirs, config.project.location_name)
    
    # Load and process the DEM
    print("\nLoading DEM data...")
    elevation_data = load_and_process_dem(dem_file)
    
    if elevation_data is None:
        print("ERROR: Could not load valid elevation data. Check coordinates and try again.")
        return None
    
    # Create visualization TIFF
    if config.create_preview_images:
        print("\nCreating visualization TIFF...")
        create_visualization_tiff(elevation_data, dem_file)
    
    # Check if we have enough valid data
    valid_pixels = np.sum(~np.isnan(elevation_data))
    total_pixels = elevation_data.size
    if valid_pixels < total_pixels * 0.1:  # Less than 10% valid data
        print(f"WARNING: Only {100*valid_pixels/total_pixels:.1f}% of pixels contain valid data")
        print("Consider adjusting your bounding box coordinates")
    
    # Create wavetable using configuration settings
    print("\nCreating wavetable...")
    wavetable = create_wavetable_from_dem(
        elevation_data, 
        num_waves=config.wavetable.num_waves, 
        num_samples=config.wavetable.num_samples, 
        direction=config.wavetable.direction,
        normalize_method=config.wavetable.normalize_method,
        detrend=config.wavetable.detrend
    )
    
    # Save wavetable
    print("\nSaving wavetable...")
    wav_file = save_wavetable_as_wav(
        wavetable, project_dirs, config.project.location_name, 
        config.wavetable.direction, config.wavetable.normalize_method, 
        sample_rate=config.wavetable.sample_rate
    )
    
    # Create visualization
    print("\nCreating visualization...")
    visualize_wavetable(
        wavetable, project_dirs, config.project.location_name, 
        config.wavetable.direction, f"{config.project.location_name.replace('_', ' ').title()}",
        show_plot=config.show_interactive_plots
    )
    
    # Create 4K frame export and animation
    print("\nCreating 4K frame export and animation...")
    (frame_dirs, gif_paths) = create_wavetable_animation(
        elevation_data, wavetable, project_dirs, config.project.location_name, 
        config.wavetable.direction, bpm=config.animation.bpm, 
        bars=config.animation.bars, fps=config.animation.frame_fps
    )
    dem_dir, dem_wave_dir = frame_dirs
    
    print(f"\nComplete! Files created:")
    print(f"  Wavetable: {wav_file}")
    print(f"  4K Frames (DEM only): {dem_dir}")
    print(f"  4K Frames (DEM + waveform): {dem_wave_dir}")
    if gif_paths:
        for gif_path in gif_paths:
            print(f"  Animation: {gif_path}")
    print(f"  Project directory: {project_dirs['base']}")
    
    print(f"\nTips for Serum:")
    print(f"  - Load the WAV file as a wavetable")
    print(f"  - Each frame is {config.wavetable.num_samples} samples (Serum standard)")
    print(f"  - Enable X-fade if you hear clicks between frames")
    print(f"  - Try different oscillator modes for varied textures")
    
    print(f"\n4K Frame Export Features:")
    print(f"  - Frames saved at 3840x2160 resolution")
    print(f"  - Smooth continuous red bar with sine easing")
    print(f"  - Interpolated waveform display matches bar position")
    print(f"  - Two frame sets: terrain-only and terrain+waveform")
    print(f"  - MP4 and GIF export options available")
    print(f"  - Use frames for high-quality video production")

if __name__ == "__main__":
    main()
