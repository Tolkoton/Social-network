-- Аргументи й голоси Майстерні (картка 29; Docs/architecture.md, «Голоси»). Пише лише `workshop/votes.py`:
-- аргумент — подія idea.argued, голос — подія vote.cast.
-- argument: текст учасника «за» чи «проти» ідеї; words — номер h- (сам текст — у Cloud Storage, читає лише human),
-- lang — мова, якою учасник його написав (та сама, що в human_text.lang). Одна сторона — один аргумент вітрини.
-- vote: один голос вітрини на ідею; by — хто вирішив: людина (так позначає її agent, сервер вірить) чи сам agent.
CREATE TABLE argument (
    idea int NOT NULL REFERENCES idea,
    showcase text NOT NULL REFERENCES showcase,
    side text NOT NULL CHECK (side IN ('for', 'against')),
    words text NOT NULL REFERENCES human_text,
    lang text NOT NULL,
    at timestamptz NOT NULL,
    PRIMARY KEY (idea, showcase, side)
);

CREATE TABLE vote (
    idea int NOT NULL REFERENCES idea,
    showcase text NOT NULL REFERENCES showcase,
    side text NOT NULL CHECK (side IN ('for', 'against')),
    by text NOT NULL CHECK (by IN ('human', 'agent')),
    at timestamptz NOT NULL,
    PRIMARY KEY (idea, showcase)
);
