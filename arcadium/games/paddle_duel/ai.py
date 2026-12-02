"""CPU opponent for Paddle Duel: predicts the ball path, reacts late and aims imperfectly."""

from __future__ import annotations

import random


def predict_y(x0, y0, vx, vy, x_target, top, bottom):
    """Height at which a ball will reach ``x_target``, unfolding bounces off the top and bottom walls."""
    if vx == 0:
        return y0
    t = (x_target - x0) / vx
    if t < 0:
        return y0
    span = bottom - top
    y = (y0 + vy * t - top) % (2 * span)
    if y > span:
        y = 2 * span - y
    return top + y


class Cpu:
    """Think-and-move controller. ``level`` 0 is friendly, 1 is hard."""

    def __init__(self, level: int):
        self.level = level
        self.react = (0.17, 0.09)[level]            # seconds between decisions (stale information in between)
        self.max_speed = (500.0, 660.0)[level]
        self.error = (48.0, 22.0)[level]           # std-dev of aim error in px
        self.aim = (0.25, 0.62)[level]             # how far from centre it tries to hit (0..1 of half height)
        self.timer = 0.0
        self.target = 0.0
        self.err = 0.0
        self.contact = 0.0

    def reroll(self, opponent_y: float, centre_y: float):
        """Pick a new aim error and contact point; called when the ball leaves the human paddle."""
        self.err = random.gauss(0, self.error)
        direction = 1.0 if opponent_y < centre_y else -1.0   # send the ball to the side the human is not on
        self.contact = direction * self.aim * random.uniform(0.5, 1.0)
        if self.level == 0 and random.random() < 0.35:
            self.contact = random.uniform(-0.3, 0.3)

    def update(self, dt, ball, paddle_x, paddle_y, half_h, top, bottom, centre_y, toward):
        """Return the vertical velocity the CPU paddle should have this frame."""
        self.timer -= dt
        if self.timer <= 0:
            self.timer += self.react
            if toward:
                y = predict_y(ball.x, ball.y, ball.vx, ball.vy, paddle_x, top, bottom)
                self.target = y + self.err - self.contact * half_h
            else:
                # drift back toward the middle while the ball is on the other side
                lean = 0.25 if self.level == 0 else 0.1
                self.target = centre_y + (ball.y - centre_y) * lean
        diff = self.target - paddle_y
        if abs(diff) < 5:
            return 0.0
        return max(-self.max_speed, min(self.max_speed, diff / 0.05))
