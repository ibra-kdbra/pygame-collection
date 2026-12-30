"""CPU opponent for Paddle Duel: sees where a straight ball would go, a moment late, and errs the more the harder a shot is for him:
one he has to run for, one that curves, and any of them once he has been made to run a lot."""

from __future__ import annotations

import math
import random


def predict(x0, y0, vx, vy, x_target, top, bottom) -> tuple[float, int]:
    """Height at which a ball will reach ``x_target``, unfolding bounces off the top and bottom walls, and how many of those there are."""
    if vx == 0:
        return y0, 0
    t = (x_target - x0) / vx
    if t < 0:
        return y0, 0
    span = bottom - top
    way = y0 + vy * t - top
    y = way % (2 * span)
    if y > span:
        y = 2 * span - y
    return top + y, abs(int(way // span))


def predict_y(x0, y0, vx, vy, x_target, top, bottom):
    return predict(x0, y0, vx, vy, x_target, top, bottom)[0]


# level 0 easy, 1 standard, 2 hard
REACT = (0.36, 0.20, 0.09)         # seconds before it reads a new shot, and between later updates
MAX_SPEED = (420.0, 600.0, 850.0)  # paddle speed cap in px/s
ERROR = (56.0, 21.0, 8.5)          # std-dev of the aim error in px, for a ball that comes straight at him
AIM = (0.25, 0.5, 0.65)            # how far from the paddle centre it tries to hit (0..1 of half height)
SERVED = 0.75                      # the first ball of a rally is an easy one: so much of the error
RAIL = (18.0, 13.0, 11.0)          # it is so many px greater for each time the ball comes off a rail (twice at most),
CURVED = (54.0, 42.0, 33.0)        # and for a ball that curves as much as it can
TIRE = (0.40, 0.50, 0.65)          # long runs tire him: so much more error for the rest of the rally for every time across the table
STEPS = 0.25                       # (which is counted without so much of each: a few steps tire nobody)
SLICE = (0.0, 0.0, 0.3)            # how often he curves a ball on purpose: only the best one can
WINDUP = 0.13                      # seconds he swings his paddle for that,
HASTE = 14.0                       # and how quickly it gets going (per second)
SURE = 2.0                         # he aims with the ends of his paddle only as far as he can be off by this many std-devs


def swung(time: float) -> float:
    """How far a paddle has gone after ``time`` seconds, for each px/s it was told to go at when it stood still."""
    return time - (1.0 - math.exp(-HASTE * time)) / HASTE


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
        self.slice = 0.0           # which way he is going to swing his paddle through this ball, if he does
        self.served = False        # the ball that is coming is the first of its rally
        self.unread = False        # and how hard it is for him is not known yet
        self.tired = 0.0           # how much running this rally has cost him, in widths of the table

    def reroll(self, opponent_y: float, centre_y: float, rally: int = 0):
        """A ball is on its way to him: pick a contact point. Called when it leaves the human paddle, or is served to him."""
        if rally <= 1:
            self.tired = 0.0
        self.served, self.unread, self.was_toward = rally == 0, True, False
        self.err = 0.0
        direction = 1.0 if opponent_y < centre_y else -1.0   # send the ball to the side the human is not on
        self.contact = direction * self.aim * self.dice.uniform(0.5, 1.0)
        if self.level == 0 and self.dice.random() < 0.35:
            self.contact = self.dice.uniform(-0.3, 0.3)
        self.slice = self.dice.choice((-1.0, 1.0)) if self.dice.random() < SLICE[self.level] else 0.0

    def _read(self, ball, paddle_x, paddle_y, half_h, top, bottom) -> None:
        """How hard this ball is for him, and so how far off he is going to be."""
        self.unread = False
        y, rails = predict(ball.x, ball.y, ball.vx, ball.vy, paddle_x, top, bottom)
        self.tired += max(0.0, abs(y - paddle_y) / (bottom - top) - STEPS)
        sigma = self.error * (SERVED if self.served else 1.0) * (1.0 + TIRE[self.level] * self.tired) + RAIL[self.level] * min(2, rails) + CURVED[self.level] * abs(ball.spin)
        self.err = self.dice.gauss(0, sigma)
        room = max(0.0, 1.0 - SURE * sigma / half_h)
        self.contact = max(-room, min(room, self.contact))

    def update(self, dt, ball, paddle_x, paddle_y, half_h, top, bottom, centre_y, toward):
        """Return the vertical velocity the CPU paddle should have this frame."""
        if toward and self.unread:
            self._read(ball, paddle_x, paddle_y, half_h, top, bottom)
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
        target = self.target
        if self.slice and toward and self.wait <= 0:
            left = (paddle_x - ball.x) / max(1.0, ball.vx)
            if left <= WINDUP:              # through the ball, so that he is where he wants to be when it arrives
                return max(-self.max_speed, min(self.max_speed, (target - paddle_y) / max(0.004, swung(left))))
            target -= self.slice * self.max_speed * swung(WINDUP)
        diff = target - paddle_y
        if abs(diff) < 5:
            return 0.0
        return max(-self.max_speed, min(self.max_speed, diff / 0.05))
