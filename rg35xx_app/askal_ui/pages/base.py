"""Abstract page contract for Open/Closed tab extensibility."""


class BasePage:
    title = "PAGE"
    allows_robot_control = False
    legend = "[SELECT] Next Page  |  [L-Stick] Move Mouse + [A] Click/Drag  |  [D-Pad] Step/Adjust  |  [X] E-STOP"

    def handle_input(self, app, dt, dpad_ready, dx, dy):
        """Process page-specific gamepad inputs. Return True if dpad repeat was consumed."""
        return False

    def render(self, app, gfx):
        """Render the page content and register any clickable/draggable hotspots."""
        raise NotImplementedError
