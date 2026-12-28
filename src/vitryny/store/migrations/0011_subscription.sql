-- Підписки вітрини на теми Майстерні (картка 26, Docs/flow.md, «Перший візит: Майстерня і підписка»). Пише лише
-- `workshop/topics.py: subscribe` — набір вітрини замінюється цілком, кожна заміна — подія subscription.changed.
-- at — коли вітрина підписалася на тему; тема, що лишилася в новому наборі, свого at не міняє.
CREATE TABLE subscription (
    showcase text REFERENCES showcase,
    topic text REFERENCES topic,
    at timestamptz NOT NULL,
    PRIMARY KEY (showcase, topic)
);
