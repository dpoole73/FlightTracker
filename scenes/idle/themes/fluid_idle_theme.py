"""Animated fluid particles driven by live solar generation and usage."""

from __future__ import annotations

from scenes.idle.idle_scene import BaseIdleScene
from scenes.idle.themes.fluid_simulation import FluidSimulation
from setup import colours, screen
from setup.configuration import Config
from utilities.solar_service import SolarService
from utilities.sun_times import is_daytime

FLUID_FRAME_PERIOD = 1.0 / 20.0


class FluidIdleTheme(BaseIdleScene):
    """300-particle SPH-style animation for a 64x32 LED panel."""

    default_display_mode = "eligible"
    frame_period = FLUID_FRAME_PERIOD

    def theme_init(self) -> None:
        self.solar = SolarService.instance()
        self.simulation = self._create_simulation()
        self.drawn_pixels: set[tuple[int, int]] = set()

    def should_display(self) -> bool:
        cfg = Config.instance()
        return is_daytime(cfg.observer_lat, cfg.observer_lng)

    def theme_reset(self) -> None:
        self.simulation = self._create_simulation()
        self.drawn_pixels.clear()

    def _create_simulation(self) -> FluidSimulation:
        simulation = FluidSimulation(
            screen.WIDTH,
            screen.HEIGHT,
            **Config.instance().fluid_simulation_settings,
        )
        self.frame_period = simulation.frame_period
        return simulation

    def draw(self) -> None:
        for x, y in self.drawn_pixels:
            self.panel.set_pixel(self.canvas, x, y, 0, 0, 0)
        self.drawn_pixels.clear()

        reading = self.solar.get()
        if reading is None or reading["consumption_power_w"] is None:
            self.simulation.set_demo_power()
        else:
            self.simulation.set_power(
                reading["current_power_w"],
                reading["consumption_power_w"],
            )

        if reading is None:
            self.simulation.set_energy_totals(0.0, 0.0)
        else:
            generation_today_wh = reading.get("energy_today_wh")
            consumption_today_wh = reading.get("consumption_energy_today_wh")
            if generation_today_wh is None or consumption_today_wh is None:
                self.simulation.set_energy_totals(0.0, 0.0)
            else:
                self.simulation.set_energy_totals(
                    generation_today_wh, consumption_today_wh
                )

        self.simulation.update(self.frame_period)
        for particle in self.simulation.active_particles():
            x = min(screen.WIDTH - 1, max(0, round(particle.x)))
            y = min(screen.HEIGHT - 1, max(0, round(particle.y)))
            colour = self._particle_colour(particle.stream)
            self.panel.set_pixel(
                self.canvas, x, y, colour.red, colour.green, colour.blue
            )
            self.drawn_pixels.add((x, y))

    def _particle_colour(self, stream: str):
        return colours.GREEN if stream == "generation" else colours.RED
