"""Small SPH-style particle simulation for the LED idle display."""

from __future__ import annotations

import math
import random


class Particle:
    def __init__(self, x: float, y: float, vx: float, vy: float, stream: str):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.stream = stream
        self.density = 1.0
        self.pressure = 0.0


class FluidSimulation:
    """A bounded two-dimensional particle fluid using a uniform neighbor grid."""

    TOTAL_PARTICLES = 300
    SUPPORT_RADIUS = 4.5
    TARGET_DENSITY = 1.2
    PRESSURE_STRENGTH = 3.0
    GRAVITY = 5.0
    VISCOSITY_STRENGTH = 0.08
    WALL_RESTITUTION = 0.8
    MAX_SPEED = 12.0
    MAX_POWER_W = 15_000.0
    HORIZONTAL_FLOW = 0.25
    POWER_FLOW = 0.75
    INITIAL_HORIZONTAL_SPEED = 1.5
    INITIAL_VERTICAL_SPEED = 1.0
    INITIAL_SPAWN_WIDTH = 0.3
    INITIAL_SPAWN_HEIGHT = 0.35
    DEMO_ACTIVITY = 0.55
    FRAME_RATE = 20

    def __init__(
        self,
        width: int = 64,
        height: int = 32,
        seed: int = 7,
        *,
        particle_count: int = TOTAL_PARTICLES,
        gravity: float = GRAVITY,
        pressure_strength: float = PRESSURE_STRENGTH,
        target_density: float = TARGET_DENSITY,
        support_radius: float = SUPPORT_RADIUS,
        viscosity_strength: float = VISCOSITY_STRENGTH,
        wall_restitution: float = WALL_RESTITUTION,
        max_speed: float = MAX_SPEED,
        max_power_w: float = MAX_POWER_W,
        horizontal_flow: float = HORIZONTAL_FLOW,
        power_flow: float = POWER_FLOW,
        initial_horizontal_speed: float = INITIAL_HORIZONTAL_SPEED,
        initial_vertical_speed: float = INITIAL_VERTICAL_SPEED,
        demo_activity: float = DEMO_ACTIVITY,
        frame_rate: int = FRAME_RATE,
    ):
        self.width = width
        self.height = height
        self.total_particles = particle_count
        self.gravity = gravity
        self.pressure_strength = pressure_strength
        self.target_density = target_density
        self.support_radius = support_radius
        self.viscosity_strength = viscosity_strength
        self.wall_restitution = wall_restitution
        self.max_speed = max_speed
        self.max_power_w = max_power_w
        self.horizontal_flow = horizontal_flow
        self.power_flow = power_flow
        self.initial_horizontal_speed = initial_horizontal_speed
        self.initial_vertical_speed = initial_vertical_speed
        self.demo_activity = demo_activity
        self.frame_rate = frame_rate
        self.frame_period = 1.0 / frame_rate
        self.particles: list[Particle] = []
        self.active_counts = {"generation": 0, "consumption": 0}
        self.activity = {"generation": 0.0, "consumption": 0.0}

        rng = random.Random(seed)
        initial_generation_count = self.total_particles // 2
        for index in range(self.total_particles):
            stream = "generation" if index < initial_generation_count else "consumption"
            direction = 1.0 if stream == "generation" else -1.0
            self.particles.append(
                Particle(
                    rng.uniform(2.0, width * self.INITIAL_SPAWN_WIDTH),
                    rng.uniform(2.0, height * self.INITIAL_SPAWN_HEIGHT),
                    direction * rng.uniform(0.0, self.initial_horizontal_speed),
                    rng.uniform(
                        -self.initial_vertical_speed, self.initial_vertical_speed
                    ),
                    stream,
                )
            )

        self.active_counts["generation"] = initial_generation_count
        self.active_counts["consumption"] = (
            self.total_particles - initial_generation_count
        )

    def set_energy_totals(self, generation_wh: float, consumption_wh: float) -> None:
        """Map today's generation/usage energy ratio to green/red particle counts."""
        generation_wh = max(0.0, generation_wh)
        consumption_wh = max(0.0, consumption_wh)
        total_energy = generation_wh + consumption_wh
        generation_ratio = generation_wh / total_energy if total_energy > 0 else 0.5
        generation_count = round(self.total_particles * generation_ratio)
        self.active_counts["generation"] = generation_count
        self.active_counts["consumption"] = self.total_particles - generation_count

        for index, particle in enumerate(self.particles):
            particle.stream = (
                "generation" if index < generation_count else "consumption"
            )

    def set_power(self, generation_w: float, consumption_w: float) -> None:
        """Map live power levels to particle activity."""
        generation_w = max(0.0, generation_w)
        consumption_w = max(0.0, consumption_w)

        for stream, power in (
            ("generation", generation_w),
            ("consumption", consumption_w),
        ):
            activity = min(1.0, max(0.0, power / self.max_power_w))
            self.activity[stream] = activity

    def set_demo_power(self) -> None:
        """Keep both streams visible when no live solar reading is available."""
        demo_power = self.max_power_w * self.demo_activity
        self.set_power(demo_power, demo_power)
        self.set_energy_totals(demo_power, demo_power)

    def active_particles(self) -> list[Particle]:
        active = []
        seen = {"generation": 0, "consumption": 0}
        for particle in self.particles:
            if seen[particle.stream] < self.active_counts[particle.stream]:
                active.append(particle)
                seen[particle.stream] += 1
        return active

    def update(self, delta_time: float) -> None:
        particles = self.active_particles()
        if not particles:
            return

        cell_size = self.support_radius
        grid: dict[tuple[int, int], list[int]] = {}
        for index, particle in enumerate(particles):
            cell = (int(particle.x // cell_size), int(particle.y // cell_size))
            grid.setdefault(cell, []).append(index)

        neighbors: list[list[int]] = []
        for particle in particles:
            cell_x = int(particle.x // cell_size)
            cell_y = int(particle.y // cell_size)
            nearby = []
            for offset_y in (-1, 0, 1):
                for offset_x in (-1, 0, 1):
                    nearby.extend(grid.get((cell_x + offset_x, cell_y + offset_y), ()))
            neighbors.append(nearby)

        radius_squared = self.support_radius * self.support_radius
        for index, particle in enumerate(particles):
            density = 0.0
            for other_index in neighbors[index]:
                other = particles[other_index]
                dx = particle.x - other.x
                dy = particle.y - other.y
                distance_squared = dx * dx + dy * dy
                if distance_squared < radius_squared:
                    influence = 1.0 - math.sqrt(distance_squared) / self.support_radius
                    density += influence * influence
            particle.density = max(density, 0.1)
            particle.pressure = (
                max(0.0, particle.density - self.target_density)
                * self.pressure_strength
            )

        accelerations: list[tuple[float, float]] = []
        for index, particle in enumerate(particles):
            direction = 1.0 if particle.stream == "generation" else -1.0
            activity = self.activity[particle.stream]
            acceleration_x = direction * (
                self.horizontal_flow + self.power_flow * activity
            )
            acceleration_y = self.gravity
            viscosity_x = 0.0
            viscosity_y = 0.0

            for other_index in neighbors[index]:
                if other_index == index:
                    continue
                other = particles[other_index]
                dx = particle.x - other.x
                dy = particle.y - other.y
                distance_squared = dx * dx + dy * dy
                if distance_squared <= 1e-8 or distance_squared >= radius_squared:
                    continue

                distance = math.sqrt(distance_squared)
                influence = 1.0 - distance / self.support_radius
                shared_pressure = (particle.pressure + other.pressure) * 0.5
                pressure_scale = (
                    shared_pressure
                    * influence
                    / max(other.density, 0.1)
                    * self.pressure_strength
                )
                acceleration_x += dx / distance * pressure_scale
                acceleration_y += dy / distance * pressure_scale
                viscosity_x += (
                    (other.vx - particle.vx) * influence * self.viscosity_strength
                )
                viscosity_y += (
                    (other.vy - particle.vy) * influence * self.viscosity_strength
                )

            accelerations.append(
                (acceleration_x + viscosity_x, acceleration_y + viscosity_y)
            )

        for particle, (acceleration_x, acceleration_y) in zip(particles, accelerations):
            particle.vx += acceleration_x * delta_time
            particle.vy += acceleration_y * delta_time
            speed = math.hypot(particle.vx, particle.vy)
            if speed > self.max_speed:
                particle.vx *= self.max_speed / speed
                particle.vy *= self.max_speed / speed

            particle.x += particle.vx * delta_time
            particle.y += particle.vy * delta_time
            self._collide_with_walls(particle)

    def _collide_with_walls(self, particle: Particle) -> None:
        if particle.x < 1.0:
            particle.x = 1.0
            particle.vx = abs(particle.vx) * self.wall_restitution
        elif particle.x > self.width - 2.0:
            particle.x = self.width - 2.0
            particle.vx = -abs(particle.vx) * self.wall_restitution

        if particle.y < 1.0:
            particle.y = 1.0
            particle.vy = abs(particle.vy) * self.wall_restitution
        elif particle.y > self.height - 2.0:
            particle.y = self.height - 2.0
            particle.vy = -abs(particle.vy) * self.wall_restitution
