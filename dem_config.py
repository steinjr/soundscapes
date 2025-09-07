#!/usr/bin/env python3
"""
DEM Wavetable Converter - Configuration System

This module provides centralized configuration management for the DEM to wavetable
conversion pipeline. It organizes all settings into logical groups and provides
a clean interface for customizing project parameters.

Author: [Author Name]
License: MIT
Version: 1.0.0
"""

import os
from dataclasses import dataclass, field

@dataclass
class ProjectConfig:
    """Project identification and naming configuration."""
    name: str = "CentralUS"
    location_name: str = "kansas_plains"
    base_path: str = "./projects/dem_wavetables"
    
    def __post_init__(self):
        # Environment override for base path
        self.base_path = os.getenv("DEM_WT_BASE", self.base_path)

@dataclass
class GeographicConfig:
    """Geographic bounds and coordinate configuration."""
    center_lat: float = 39.8283  # Geographic center of US (Lebanon, Kansas)
    center_lon: float = -98.5795
    bounding_box_size_km: float = 15.0
    dem_source: str = 'glo_30'  # ALOS World 3D DEM
    aspect_ratio: float = 16.0/9.0  # 4K aspect ratio (1.777...)
    force_aspect_ratio: bool = True  # Force exact aspect ratio for video
    
    def get_bounding_box(self):
        """Calculate bounding box from center point and size."""
        import math
        
        if self.force_aspect_ratio:
            # Calculate dimensions to match exact aspect ratio
            # aspect_ratio = width/height = longitude_span/latitude_span
            
            # Start with latitude span (height)
            delta_lat = self.bounding_box_size_km / 111.0
            
            # Calculate longitude span to match aspect ratio
            # Need to account for latitude distortion
            cos_lat = math.cos(math.radians(self.center_lat))
            delta_lon_km = self.bounding_box_size_km * self.aspect_ratio
            delta_lon = delta_lon_km / (111.0 * cos_lat)
            
            north = self.center_lat + delta_lat / 2.0
            south = self.center_lat - delta_lat / 2.0
            east = self.center_lon + delta_lon / 2.0
            west = self.center_lon - delta_lon / 2.0
        else:
            # Original square bounding box
            delta_lat = self.bounding_box_size_km / 111.0
            delta_lon = self.bounding_box_size_km / (111.0 * math.cos(math.radians(self.center_lat)))
            
            north = self.center_lat + delta_lat / 2.0
            south = self.center_lat - delta_lat / 2.0
            east = self.center_lon + delta_lon / 2.0
            west = self.center_lon - delta_lon / 2.0
        
        return north, south, east, west

@dataclass
class WavetableConfig:
    """Wavetable generation parameters."""
    num_waves: int = 128
    num_samples: int = 2048
    direction: str = 'vertical'  # 'horizontal' or 'vertical'
    normalize_method: str = 'global'  # 'global', 'individual', 'percentile'
    detrend: str = 'mean'  # 'none' or 'mean'
    sample_rate: int = 48000
    
    def __post_init__(self):
        if self.direction not in ['horizontal', 'vertical']:
            raise ValueError("direction must be 'horizontal' or 'vertical'")
        if self.normalize_method not in ['global', 'individual', 'percentile']:
            raise ValueError("normalize_method must be 'global', 'individual', or 'percentile'")
        if self.detrend not in ['none', 'mean']:
            raise ValueError("detrend must be 'none' or 'mean'")

@dataclass
class AnimationConfig:
    """Animation and export configuration."""
    # Frame export settings
    export_4k_frames: bool = True
    frame_fps: int = 30
    frameset_name_dem: str = "frames_4k_full_dem"
    frameset_name_dem_wave: str = "frames_4k_dem_plus_wave"
    
    # Output format settings
    save_gif_from_frames: bool = False
    save_mp4_from_frames: bool = True
    
    # Animation timing
    bpm: int = 100
    bars: int = 4
    
    # Visual enhancement settings
    use_enhanced_lighting: bool = True
    show_elevation_particles: bool = True
    particle_density: int = 40  # particles across width/height

@dataclass
class DEMWavetableConfig:
    """Master configuration container for all DEM wavetable settings."""
    project: ProjectConfig = field(default_factory=ProjectConfig)
    geographic: GeographicConfig = field(default_factory=GeographicConfig)
    wavetable: WavetableConfig = field(default_factory=WavetableConfig)
    animation: AnimationConfig = field(default_factory=AnimationConfig)
    
    # Processing options
    show_interactive_plots: bool = False
    create_preview_images: bool = True
    verbose_output: bool = True
    
    @classmethod
    def from_dict(cls, config_dict: dict) -> 'DEMWavetableConfig':
        """Create configuration from dictionary (useful for JSON/YAML loading)."""
        project_data = config_dict.get('project', {})
        geographic_data = config_dict.get('geographic', {})
        wavetable_data = config_dict.get('wavetable', {})
        animation_data = config_dict.get('animation', {})
        
        return cls(
            project=ProjectConfig(**project_data),
            geographic=GeographicConfig(**geographic_data),
            wavetable=WavetableConfig(**wavetable_data),
            animation=AnimationConfig(**animation_data),
            show_interactive_plots=config_dict.get('show_interactive_plots', False),
            create_preview_images=config_dict.get('create_preview_images', True),
            verbose_output=config_dict.get('verbose_output', True)
        )
    
    def to_dict(self) -> dict:
        """Export configuration to dictionary (useful for JSON/YAML saving)."""
        return {
            'project': {
                'name': self.project.name,
                'location_name': self.project.location_name,
                'base_path': self.project.base_path
            },
            'geographic': {
                'center_lat': self.geographic.center_lat,
                'center_lon': self.geographic.center_lon,
                'bounding_box_size_km': self.geographic.bounding_box_size_km,
                'dem_source': self.geographic.dem_source
            },
            'wavetable': {
                'num_waves': self.wavetable.num_waves,
                'num_samples': self.wavetable.num_samples,
                'direction': self.wavetable.direction,
                'normalize_method': self.wavetable.normalize_method,
                'detrend': self.wavetable.detrend,
                'sample_rate': self.wavetable.sample_rate
            },
            'animation': {
                'export_4k_frames': self.animation.export_4k_frames,
                'frame_fps': self.animation.frame_fps,
                'frameset_name_dem': self.animation.frameset_name_dem,
                'frameset_name_dem_wave': self.animation.frameset_name_dem_wave,
                'save_gif_from_frames': self.animation.save_gif_from_frames,
                'save_mp4_from_frames': self.animation.save_mp4_from_frames,
                'bpm': self.animation.bpm,
                'bars': self.animation.bars,
                'use_enhanced_lighting': self.animation.use_enhanced_lighting,
                'show_elevation_particles': self.animation.show_elevation_particles,
                'particle_density': self.animation.particle_density
            },
            'show_interactive_plots': self.show_interactive_plots,
            'create_preview_images': self.create_preview_images,
            'verbose_output': self.verbose_output
        }
    
    def print_summary(self):
        """Print a formatted summary of current configuration."""
        north, south, east, west = self.geographic.get_bounding_box()
        
        print(f"Configuration Summary:")
        print(f"  Project: {self.project.name}")
        print(f"  Location: {self.project.location_name}")
        print(f"  Center: {self.geographic.center_lat:.6f}°N, {self.geographic.center_lon:.6f}°W")
        print(f"  Bounding box: {self.geographic.bounding_box_size_km} km")
        print(f"  Calculated bounds: N{north:.6f}, S{south:.6f}, E{east:.6f}, W{west:.6f}")
        print(f"  Direction: {self.wavetable.direction} ("
              f"{'east—west profiles; bar moves north—south' if self.wavetable.direction=='horizontal' else 'north—south profiles; bar moves east—west'})")
        print(f"  Wavetable: {self.wavetable.num_waves} waves × {self.wavetable.num_samples} samples")
        print(f"  Normalization: {self.wavetable.normalize_method}")
        print(f"  4K Frame Export: {'Enabled' if self.animation.export_4k_frames else 'Disabled'}")
        print(f"  GIF Creation: {'Enabled' if self.animation.save_gif_from_frames else 'Disabled'}")
        print(f"  MP4 Creation: {'Enabled' if self.animation.save_mp4_from_frames else 'Disabled'}")
        print(f"  Frame Rate: {self.animation.frame_fps} fps")

# Global configuration instance
config = DEMWavetableConfig()

def set_global_config(new_config: DEMWavetableConfig):
    """Update the global configuration instance."""
    global config
    config = new_config

def get_global_config() -> DEMWavetableConfig:
    """Get the current global configuration instance."""
    return config

# Convenience function for quick configuration updates
def update_config(**kwargs):
    """Update specific configuration values using dot notation.
    
    Examples:
        update_config(project_name="California", center_lat=37.7749)
        update_config(wavetable_direction="horizontal", animation_fps=60)
    """
    global config
    
    # Map flat keys to nested structure
    key_mapping = {
        'project_name': ('project', 'name'),
        'location_name': ('project', 'location_name'),
        'base_path': ('project', 'base_path'),
        'center_lat': ('geographic', 'center_lat'),
        'center_lon': ('geographic', 'center_lon'),
        'bounding_box_size_km': ('geographic', 'bounding_box_size_km'),
        'dem_source': ('geographic', 'dem_source'),
        'wavetable_direction': ('wavetable', 'direction'),
        'wavetable_normalize': ('wavetable', 'normalize_method'),
        'num_waves': ('wavetable', 'num_waves'),
        'num_samples': ('wavetable', 'num_samples'),
        'animation_fps': ('animation', 'frame_fps'),
        'export_4k': ('animation', 'export_4k_frames'),
        'save_gif': ('animation', 'save_gif_from_frames'),
        'save_mp4': ('animation', 'save_mp4_from_frames'),
        'bpm': ('animation', 'bpm'),
        'bars': ('animation', 'bars')
    }
    
    for key, value in kwargs.items():
        if key in key_mapping:
            section, attr = key_mapping[key]
            setattr(getattr(config, section), attr, value)
        else:
            print(f"Warning: Unknown configuration key '{key}' ignored")