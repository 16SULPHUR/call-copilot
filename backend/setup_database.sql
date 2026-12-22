-- Run once, as the PostgreSQL admin, to give this project its own user and databases.
--
-- The app never logs in as the admin. This user owns only the two databases below, so even a bad bug
-- here cannot change the other projects that share your PostgreSQL.
--
-- The password is in this file on purpose: it only protects made-up data on your own laptop.
-- An online database gets a real password, kept in its settings and never in the repository.

CREATE ROLE call_copilot LOGIN PASSWORD 'call_copilot';
CREATE DATABASE call_copilot OWNER call_copilot;       -- what you see when you run the app
CREATE DATABASE call_copilot_test OWNER call_copilot;  -- used by the automated tests
