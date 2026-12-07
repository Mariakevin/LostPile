import unittest

from lostpile.core.config import VALID_THEMES
from lostpile.core.state import IslandState, Spring
from lostpile.ui.theme import build_theme_tokens


class StateAndThemeTest(unittest.TestCase):
    def test_island_state_transitions_and_subscriptions(self):
        state = IslandState()
        seen: list[str] = []
        unsub = state.subscribe(seen.append)

        self.assertEqual(state.mode, "pill")
        self.assertFalse(state.collapse())
        self.assertEqual(seen, [])

        self.assertTrue(state.show_peek())
        self.assertEqual(state.mode, "peek")
        self.assertTrue(state.expand())
        self.assertEqual(state.mode, "expanded")
        self.assertEqual(seen, ["peek", "expanded"])

        self.assertFalse(state.expand())
        self.assertEqual(state.toggle(), "pill")
        self.assertEqual(seen, ["peek", "expanded", "pill"])

        unsub()
        unsub()
        self.assertEqual(state.toggle(), "expanded")
        self.assertEqual(seen, ["peek", "expanded", "pill"])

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

    def test_build_theme_tokens_sanitizes_untrusted_values(self):
        tok = build_theme_tokens({"accent": "#123; bad", "opacity": float("nan")})
        self.assertEqual(tok.accent, "#ff9f0a")
        self.assertAlmostEqual(tok.opacity, 0.96, places=2)
        self.assertTrue(tok.top_color.isValid())
        self.assertTrue(tok.bottom_color.isValid())

        dyn = build_theme_tokens({"accent": "#ff9f0a"}, resolved_accent="#38BDF8")
        self.assertEqual(dyn.accent, "#38bdf8")

        for theme in VALID_THEMES:
            themed = build_theme_tokens({"theme": theme, "accent": "#ff9f0a"})
            self.assertEqual(themed.theme, theme)
            self.assertGreater(themed.top_color.alpha(), 0)
            self.assertGreater(themed.border_color.alpha(), 0)

    def test_theme_tokens_expose_opaque_paper_and_rule_stocks(self):
        for theme in VALID_THEMES:
            tokens = build_theme_tokens({"theme": theme, "accent": "#ff9f0a"})
            self.assertEqual(tokens.paper.alpha(), 255, theme)
            self.assertGreater(tokens.rule.alpha(), 0, theme)
            for color in (tokens.top_color, tokens.bottom_color):
                self.assertGreaterEqual(color.alpha(), 0, theme)
                self.assertLessEqual(color.alpha(), 255, theme)


if __name__ == "__main__":
    unittest.main()
