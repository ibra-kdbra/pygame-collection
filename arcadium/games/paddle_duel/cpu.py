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


# level 0 easy, 1 standard, 2 hard
REACT = (0.40, 0.20, 0.08)         # seconds before it reads a new shot, and between later updates
MAX_SPEED = (380.0, 600.0, 850.0)  # paddle speed cap in px/s
ERROR = (85.0, 30.0, 12.0)         # std-dev of the aim error in px
AIM = (0.3, 0.5, 0.75)         # how far from the paddle centre it tries to hit (0..1 of half height)
TIRE_FROM = 6                      # after this many hits in a rally the aim error keeps growing
TIRE_RATE = (0.08, 0.08, 0.1)     # extra error per hit beyond that, as a fraction of the base


class Cpu:
    """Think-and-move controller. ``level`` 0 is friendly, 1 standard, 2 hard. ``dice``: what its errors are thrown with."""

    def __init__(self, level: int, dice=random):
        self.level = level
        self.dice = dice
        self.react = REACT[level]
        self.max_speed = MAX_SPEED[level]
        self.error = ERROR[level]
        self.aim = AIM[level]
        self.timer = 0.0
        self.wait = 0.0            # reaction time: it has not read the new shot yet
        self.was_toward = False
        self.target = 0.0
        self.err = 0.0
        self.contact = 0.0

    def reroll(self, opponent_y: float, centre_y: float, rally: int = 0):
        """Pick a new aim error and contact point; called when the ball leaves the human paddle."""
        tired = 1.0 + TIRE_RATE[self.level] * max(0, rally - TIRE_FROM)
        self.err = self.dice.gauss(0, self.error * tired)
        direction = 1.0 if opponent_y < centre_y else -1.0   # send the ball to the side the human is not on
        self.contact = direction * self.aim * self.dice.uniform(0.5, 1.0)
        if self.level == 0 and self.dice.random() < 0.35:
            self.contact = self.dice.uniform(-0.3, 0.3)

    def update(self, dt, ball, paddle_x, paddle_y, half_h, top, bottom, centre_y, toward):
        """Return the vertical velocity the CPU paddle should have this frame."""
        if toward and not self.was_toward:
            self.wait = self.react        # a shot just left the human paddle: it takes a moment to read it
        self.was_toward = toward
        self.wait = max(0.0, self.wait - dt)
        self.timer -= dt
        if self.timer <= 0 and self.wait <= 0:
            self.timer = self.react
            if toward:
                y = predict_y(ball.x, ball.y, ball.vx, ball.vy, paddle_x, top, bottom)
                self.target = y + self.err - self.contact * half_h
            else:
                # drift back toward the middle while the ball is on the other side
                lean = (0.25, 0.15, 0.1)[self.level]
                self.target = centre_y + (ball.y - centre_y) * lean
        diff = self.target - paddle_y
        if abs(diff) < 5:
            return 0.0
        return max(-self.max_speed, min(self.max_speed, diff / 0.05))
