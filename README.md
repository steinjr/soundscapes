# Soundscapes

Convert Digital Elevation Model (DEM) terrain data into audio wavetables for music synthesis. Downloads geographic elevation data, processes it into cross-sectional audio waveforms, and exports both audio files and high-quality 4K video animations showing the terrain-to-audio conversion process.

## Features

- **Automated DEM Data Download**: Uses dem-stitcher to fetch 30m resolution terrain data
- **4K Video Export**: Generates 3840×2160 resolution animations with 16:9 aspect ratio
- **Serum-Compatible Wavetables**: Exports 128-frame wavetables at 2048 samples per frame
- **Multiple Export Formats**: WAV audio files, MP4 videos, and optional GIF animations
- **Centralized Configuration**: Easy project management with structured configuration system
- **Geographic Flexibility**: Works with any global coordinates using center point + bounding box

## Installation

### Requirements
- Python 3.8+
- Internet connection for DEM data download

### Dependencies
```bash
pip install numpy matplotlib rasterio dem-stitcher imageio pathlib
```

### Optional Dependencies
For MP4 export:
```bash
pip install imageio-ffmpeg
```

## Quick Start

1. **Clone or download** this repository
2. **Install dependencies** (see above)
3. **Run the script**:
   ```bash
   python dem_wavetable.py
   ```

The default configuration processes a 15km×15km area centered on the geographic center of the United States (Lebanon, Kansas).

## Configuration

### Basic Usage
Edit the configuration at the top of the `main()` function in `dem_wavetable.py`:

```python
# Customize for your project
update_config(
    project_name="MyProject",
    location_name="my_location",
    center_lat=40.7128,     # New York City
    center_lon=-74.0060,
    bounding_box_size_km=20.0
)
```

### Configuration Options

| Parameter | Description | Default |
|-----------|-------------|---------|
| `project_name` | Project folder name | "CentralUS" |
| `location_name` | Location identifier for files | "kansas_plains" |
| `center_lat` | Center latitude (decimal degrees) | 39.8283 |
| `center_lon` | Center longitude (decimal degrees) | -98.5795 |
| `bounding_box_size_km` | Area size in kilometers | 15.0 |
| `wavetable_direction` | "horizontal" or "vertical" | "vertical" |
| `num_waves` | Number of waveforms in wavetable | 128 |
| `animation_fps` | Frame rate for video export | 30 |
| `export_4k` | Enable 4K frame export | True |
| `save_mp4` | Export MP4 videos | True |

### Advanced Configuration
For detailed configuration options, see `dem_config.py`. The configuration system supports:
- Geographic settings (coordinates, DEM source)
- Wavetable parameters (normalization, detrending)
- Animation settings (frame rate, duration)
- Export options (formats, quality)

## Output Files

The script creates an organized project directory:

```
projects/
└── ProjectName/
    ├── dem_data/           # Downloaded DEM files (.tif)
    ├── wavetables/         # Audio files (.wav)
    ├── visualizations/     # Images and videos
    │   ├── frames_4k_full_dem/     # 4K terrain frames
    │   ├── frames_4k_dem_plus_wave/ # 4K terrain+waveform frames
    │   ├── location_name.mp4       # Final animation
    │   └── preview images
    └── metadata/           # Project information
```

## Usage with Serum

1. **Load the WAV file** as a wavetable in Serum
2. **Each frame** represents 2048 samples (Serum standard)
3. **Enable X-fade** if you hear clicks between frames
4. **Experiment** with different oscillator modes for varied textures

## Examples

### Mountain Terrain
```python
update_config(
    project_name="Colorado",
    location_name="rocky_mountains",
    center_lat=39.7392,
    center_lon=-104.9903,
    bounding_box_size_km=25.0,
    wavetable_direction="horizontal"
)
```

### Coastal Area
```python
update_config(
    project_name="California",
    location_name="big_sur_coast",
    center_lat=36.2704,
    center_lon=-121.8081,
    bounding_box_size_km=30.0,
    wavetable_normalize="percentile"
)
```

### High-Quality Export
```python
update_config(
    project_name="HighRes",
    location_name="detailed_terrain",
    num_waves=256,          # More detail
    animation_fps=60,       # Smoother video
    bars=8,                 # Longer animation
    save_gif=False,         # Skip GIF (large files)
    save_mp4=True           # MP4 only
)
```

## Technical Details

### Geographic Data
- **Source**: ALOS World 3D DEM (30m resolution)
- **Coverage**: Global (no authentication required)
- **Format**: GeoTIFF with proper georeferencing
- **Aspect Ratio**: Automatically calculated for 4K (16:9)

### Audio Processing
- **Sample Rate**: 48kHz (configurable)
- **Bit Depth**: 16-bit signed integers
- **Normalization**: Multiple methods (global, individual, percentile)
- **Detrending**: Optional DC offset removal

### Video Export
- **Resolution**: 3840×2160 (4K UHD)
- **Frame Rate**: 30fps (configurable up to 60fps)
- **Compression**: H.264 (MP4) or LZW (GIF)
- **Enhanced Features**: Hillshading, elevation particles, smooth scanning

## Development

### Project Structure
- `dem_wavetable.py` - Main application
- `dem_config.py` - Configuration system

## Troubleshooting

### Common Issues

**"No valid elevation data found"**
- Check your coordinates are valid (latitude: -90 to 90, longitude: -180 to 180)
- Try a different location or larger bounding box
- Verify internet connection for DEM download

**"ModuleNotFoundError: No module named 'dem_stitcher'"**
```bash
pip install dem-stitcher
```

**Large file sizes**
- MP4 files are much smaller than GIFs
- Reduce `animation_fps` or `bars` for shorter videos
- Use smaller `bounding_box_size_km` for less detail

**Memory issues**
- Reduce `num_waves` (try 64 instead of 128)
- Use smaller `bounding_box_size_km`
- Disable 4K export: `export_4k=False`

## License

MIT License - see LICENSE file for details.

## Acknowledgments

- **dem-stitcher**: Geographic data download
- **ALOS World 3D**: 30m resolution DEM data
- **rasterio**: Geographic data processing
- **matplotlib**: Visualization and animation