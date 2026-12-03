from unittest.mock import MagicMock

from scenes.idle import idle_scene
from scenes.idle.themes.fluid_idle_theme import FluidIdleTheme
from scenes.idle.themes.fluid_simulation import FluidSimulation, Particle
from setup.configuration import DEFAULTS, IDLE_THEME_CHOICES, Config


def test_fluid_theme_is_available_in_idle_rotation():
    assert "fluid" in IDLE_THEME_CHOICES
    assert "fluid" in idle_scene._load_themes()

    cfg = Config.__new__(Config)
    cfg.data_store = {"idle_theme_order": ["fluid", "unknown"]}
    assert cfg.idle_theme_order == ["fluid"]


def test_fluid_settings_are_validated_and_applied_to_the_simulation():
    cfg = Config.__new__(Config)
    cfg.data_store = {
        **DEFAULTS,
        "fluid_particle_count": 900,
        "fluid_gravity": -3.0,
        "fluid_pressure_strength": 4.5,
        "fluid_frame_rate": 60,
    }

    settings = cfg.fluid_simulation_settings
    assert settings["particle_count"] == 500
    assert settings["gravity"] == 0.0
    assert settings["pressure_strength"] == 4.5
    assert settings["frame_rate"] == 30

    simulation = FluidSimulation(**settings)
    assert simulation.total_particles == 500
    assert simulation.gravity == 0.0
    assert simulation.pressure_strength == 4.5
    assert simulation.frame_period == 1.0 / 30.0


def test_fluid_settings_form_values_are_clamped():
    from web.app import parse_settings_form

    cfg = Config.__new__(Config)
    cfg.data_store = DEFAULTS.copy()

    parsed = parse_settings_form(
        {
            "fluid_particle_count": "501",
            "fluid_gravity": "nan",
            "fluid_pressure_strength": "4.5",
        },
        cfg,
    )

    assert parsed["fluid_particle_count"] == 500
    assert parsed["fluid_gravity"] == cfg.fluid_simulation_settings["gravity"]
    assert parsed["fluid_pressure_strength"] == 4.5


def test_daily_energy_ratio_controls_color_counts_with_fixed_population():
    simulation = FluidSimulation(seed=1)

    simulation.set_power(7_500.0, 30_000.0)
    simulation.set_energy_totals(7_500.0, 30_000.0)
    assert simulation.active_counts == {"generation": 60, "consumption": 240}
    assert simulation.activity == {"generation": 0.5, "consumption": 1.0}
    assert len(simulation.active_particles()) == 300

    simulation.set_energy_totals(0.0, 0.0)
    assert simulation.active_counts == {"generation": 150, "consumption": 150}
    assert len(simulation.active_particles()) == 300

    simulation.set_demo_power()
    assert simulation.active_counts == {"generation": 150, "consumption": 150}
    assert len(simulation.active_particles()) == 300


def test_equal_daily_energy_totals_produce_an_even_color_split():
    simulation = FluidSimulation(seed=8)
    simulation.set_power(15_000.0, 1_000.0)
    simulation.set_energy_totals(12_500.0, 12_500.0)

    assert simulation.active_counts == {"generation": 150, "consumption": 150}
    assert simulation.activity == {"generation": 1.0, "consumption": 1_000.0 / 15_000.0}


def test_density_and_wall_bounce_are_applied():
    simulation = FluidSimulation(seed=2)
    simulation.set_power(15_000.0, 0.0)
    first, second = simulation.particles[:2]
    first.x, first.y = 20.0, 15.0
    second.x, second.y = 21.0, 15.0
    simulation.active_counts["generation"] = 2
    simulation.update(0.05)
    assert first.density > 1.0
    assert second.density > 1.0

    simulation.active_counts["generation"] = 1
    first.x, first.y = 1.1, 15.0
    first.vx, first.vy = -4.0, 0.0
    simulation.update(0.05)
    assert first.x >= 1.0
    assert first.vx > 0.0


def test_particle_pressure_pushes_close_particles_apart():
    simulation = FluidSimulation(seed=4)
    simulation.set_power(7_500.0, 0.0)
    first, second = simulation.particles[:2]
    first.x, first.y = 20.0, 15.0
    second.x, second.y = 21.0, 15.0
    initial_distance = 1.0
    simulation.active_counts = {"generation": 2, "consumption": 0}

    for _ in range(20):
        simulation.update(0.05)

    final_distance = ((first.x - second.x) ** 2 + (first.y - second.y) ** 2) ** 0.5
    assert final_distance > initial_distance


def test_gravity_moves_particles_downward_more_than_sideways():
    simulation = FluidSimulation(seed=3)
    particle = simulation.particles[0]
    simulation.active_counts = {"generation": 1, "consumption": 0}
    simulation.activity["generation"] = 0.5
    particle.x, particle.y = 20.0, 5.0
    particle.vx, particle.vy = 0.0, 0.0

    for _ in range(20):
        simulation.update(0.05)

    assert 6.0 < particle.y < 10.0
    assert abs(particle.x - 20.0) < 1.0


def test_particles_spawn_tightly_packed_in_the_top_left():
    simulation = FluidSimulation(seed=5)

    assert all(
        particle.x <= simulation.width * simulation.INITIAL_SPAWN_WIDTH
        for particle in simulation.particles
    )
    assert all(
        particle.y <= simulation.height * simulation.INITIAL_SPAWN_HEIGHT
        for particle in simulation.particles
    )


def test_fluid_theme_uses_live_power_and_draws_each_stream():
    theme = FluidIdleTheme.__new__(FluidIdleTheme)
    theme.panel = MagicMock()
    theme.canvas = object()
    theme.solar = MagicMock()
    theme.solar.get.return_value = {
        "current_power_w": 5_000.0,
        "consumption_power_w": 2_500.0,
        "energy_today_wh": 10_000.0,
        "consumption_energy_today_wh": 10_000.0,
    }
    theme.simulation = MagicMock()
    theme.simulation.active_particles.return_value = [
        Particle(4.0, 5.0, 0.0, 0.0, "generation"),
        Particle(8.0, 9.0, 0.0, 0.0, "consumption"),
    ]
    theme.simulation.activity = {"generation": 0.5, "consumption": 0.25}
    theme.drawn_pixels = set()

    theme.draw()

    theme.simulation.set_power.assert_called_once_with(5_000.0, 2_500.0)
    theme.simulation.set_energy_totals.assert_called_once_with(10_000.0, 10_000.0)
    theme.simulation.update.assert_called_once_with(1.0 / 20.0)
    assert theme.panel.set_pixel.call_count == 2
    assert theme.drawn_pixels == {(4, 5), (8, 9)}
    assert theme.panel.set_pixel.call_args_list[0].args[1:] == (4, 5, 0, 200, 0)
    assert theme.panel.set_pixel.call_args_list[1].args[1:] == (8, 9, 255, 0, 0)


def test_fluid_theme_uses_demo_split_when_a_power_reading_is_missing():
    theme = FluidIdleTheme.__new__(FluidIdleTheme)
    theme.panel = MagicMock()
    theme.canvas = object()
    theme.solar = MagicMock()
    theme.solar.get.return_value = {
        "current_power_w": 5_000.0,
        "consumption_power_w": None,
    }
    theme.simulation = MagicMock()
    theme.simulation.active_particles.return_value = []
    theme.drawn_pixels = set()

    theme.draw()

    theme.simulation.set_demo_power.assert_called_once_with()
    theme.simulation.set_power.assert_not_called()
    theme.simulation.set_energy_totals.assert_called_once_with(0.0, 0.0)
