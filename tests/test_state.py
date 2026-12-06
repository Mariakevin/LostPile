import unittest

from lostpile.core.state import IslandState, Spring
from lostpile.ui.style import build_css


class StateAndStyleTest(unittest.TestCase):
    def test_island_state_transitions_and_subscriptions(self):
        state = IslandState()
        seen: list[str] = []
        unsub = state.subscribe(seen.append)

        self.assertEqual(state.mode, "pill")
        self.assertFalse(state.collapse())
        self.assertEqual(seen, [])

        self.assertTrue(state.expand())
        self.assertEqual(state.mode, "expanded")
        self.assertEqual(seen, ["expanded"])

        self.assertFalse(state.expand())
        self.assertEqual(state.toggle(), "pill")
        self.assertEqual(seen, ["expanded", "pill"])

        unsub()
        unsub()
        self.assertEqual(state.toggle(), "expanded")
        self.assertEqual(seen, ["expanded", "pill"])

    def test_spring_converges_and_clamps_dt_spikes(self):
        spring = Spring(initial=0.0, stiffness=340.0, damping=30.0)
        spring.set_target(1.0)

        val, settled = spring.step(5.0)
        self.assertGreaterEqual(val, 0.0)
        self.assertLessEqual(val, 1.2)
        self.assertFalse(settled)

        for _ in range(120):
            val, settled = spring.step(1.0 / 60.0)
            if settled:
                break

        self.assertTrue(settled)
        self.assertEqual(val, 1.0)
        self.assertEqual(spring.velocity, 0.0)

    def test_build_css_sanitizes_untrusted_values(self):
        css = build_css({"accent": "#123; background: red", "opacity": float("nan")})
        self.assertNotIn("background: red", css)
        self.assertIn("@define-color lp_accent #ff9f0a;", css)
        self.assertIn("@define-color lp_bg rgba(11, 11, 15, 0.960);", css)


if __name__ == "__main__":
    unittest.main()
