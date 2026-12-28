-- Ідеї Майстерні (картка 28; Docs/architecture.md, «Майстерня»). Пише лише `workshop/ideas.py: add`, кожна ідея —
-- подія idea.added. words — номер h- тексту ідеї (сам текст — у Cloud Storage, читає лише human); мова — у
-- human_text.lang, тут її немає. lever і value — разом або обидва NULL: value — ціле (number) чи код вибору (choice).
-- version_of — версія іншої ідеї; combines — два різні номери ідей, які ця поєднує; обидва зв'язки разом — ні.
-- voting_until — коли закінчується голосування (картка 29).
CREATE TABLE idea (
    number serial PRIMARY KEY,
    showcase text NOT NULL REFERENCES showcase,
    topic text NOT NULL REFERENCES topic,
    lever text NULL REFERENCES lever,
    value jsonb NULL,
    words text NOT NULL REFERENCES human_text,
    version_of int NULL REFERENCES idea,
    combines int[] NULL,
    state text NOT NULL CHECK (state IN ('open', 'voting', 'accepted', 'declined')),
    voting_until timestamptz NULL,
    created_at timestamptz NOT NULL,
    CHECK ((lever IS NULL) = (value IS NULL)),
    CHECK (version_of IS NULL OR combines IS NULL),
    CHECK (combines IS NULL OR (cardinality(combines) = 2 AND combines[1] <> combines[2]))
);
CREATE INDEX idea_topic_state ON idea (topic, state, number DESC);
