"""Group consecutive sampled flights using demo time. Display on wall time."""
from collections import deque
from math import dist
from goldsrc import penalty_check


class Runs:
    def __init__(self):
        self.issue = None
        self.origins = deque(maxlen=3)
        self.end = None
        self.streak = 0
        self.count = self.gains = self.turns = self.matches = 0
        self.air_loss = self.transition_loss = self.peak = 0
        self.cap = None
        self.flying = False

    def launch(self, previous, state):
        if not self.end or not 0 < state.t - self.end.t <= .45:
            self.__init__()
            self.initial = state.speed
        else:
            self.transition_loss += max(0, self.end.speed - state.speed)
        self.origins.append(state)
        self.cap = self.cap or penalty_check(previous, state)
        self.flying = True
        self.sample(state)

    def sample(self, state, previous=None):
        self.peak = max(self.peak, state.speed)
        if previous is None:
            return
        key = state.buttons & (512 | 1024)
        turn = (state.yaw - previous.yaw + 180) % 360 - 180
        if 0 < abs(turn) < 180 and ((key == 512 and state.side < 0)
                                    or (key == 1024 and state.side > 0)):
            self.turns += 1
            self.matches += (key == 512) == (turn > 0)

    def check_progress(self, end):
        # Training thresholds, independent of server speed limits.
        if end.speed < 180:
            return 'Low speed. Build a running start before jumping.'
        if end.speed < .70 * self.peak:
            return 'Momentum lost. Rebuild speed before chaining hops.'
        for start in self.origins:
            if start.xyz and end.xyz and end.t > start.t:
                progress = dist(start.xyz[:2], end.xyz[:2]) / (end.t - start.t)
                if progress < 90:
                    return 'Little ground covered. Widen your turns and aim ahead.'
        return None

    def land(self, end, delta, now):
        self.sample(end)
        gained = round(end.speed - self.end.speed, 2) > 0 if self.end else delta > 0
        self.issue = self.check_progress(end)
        self.streak = self.streak + 1 if gained and not self.issue else 0
        self.end = end
        self.landed = now
        self.flying = False
        self.count += 1
        self.gains += gained and not self.issue
        self.air_loss += max(0, -delta)

    def rain(self, now):
        if self.streak < 3 or now - self.landed >= (.65 if not self.flying else 1.5):
            return 0
        return self.streak

    def view(self, now):
        if self.flying or self.count < 2 or not .65 <= now - self.landed < 7.65:
            return None
        net = self.end.speed - self.initial
        stats = (f'{self.count} hops   ·   {self.gains} clean gains   ·   '
                 f'Peak {self.peak:.0f} UPS   ·   Net {net:+.1f} UPS')
        if self.turns >= 12:
            stats += f'   ·   A/D {self.matches/self.turns:.0%}'
        if self.cap:
            cue = f"Possible speed cut. Try taking off below {self.cap['assumed_limit']:.0f} UPS."
        elif self.issue:
            cue = self.issue
        elif self.turns >= 12 and self.matches < .85 * self.turns:
            cue = 'Switch A to D as the mouse turns right. Switch back as it turns left.'
        elif self.transition_loss > max(3, self.air_loss):
            cue = 'Speed dropped between hops. Start scrolling just before landing.'
        elif self.air_loss > 3:
            cue = 'Speed dropped in flight. Try smoother turns and compare your air gain.'
        else:
            cue = 'Keep that rhythm. Try adding one more hop at the same pace.'
        return dict(stats=stats, cue=cue)
