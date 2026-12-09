-- PostgreSQL schema (reference). The app creates these tables itself on first start.

CREATE TABLE app_state (
	key VARCHAR(50) NOT NULL,
	value VARCHAR(200) NOT NULL,
	PRIMARY KEY (key)
);

CREATE TABLE chats (
	title VARCHAR(100) NOT NULL,
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE collections (
	kind VARCHAR(10) NOT NULL,
	name VARCHAR(100) NOT NULL,
	color VARCHAR(7) NOT NULL,
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX ix_collections_kind ON collections (kind);

CREATE TABLE habits (
	name VARCHAR(200) NOT NULL,
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE notifications (
	id SERIAL NOT NULL,
	title VARCHAR(300) NOT NULL,
	body TEXT NOT NULL,
	read BOOLEAN NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX ix_notifications_read ON notifications (read);

CREATE TABLE push_subscriptions (
	id SERIAL NOT NULL,
	endpoint TEXT NOT NULL,
	p256dh VARCHAR(200) NOT NULL,
	auth VARCHAR(100) NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (endpoint)
);

CREATE TABLE reminders (
	title VARCHAR(300) NOT NULL,
	message TEXT NOT NULL,
	remind_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	repeat VARCHAR(10) NOT NULL,
	anchor_day INTEGER,
	active BOOLEAN NOT NULL,
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX ix_reminders_active ON reminders (active);
CREATE INDEX ix_reminders_remind_at ON reminders (remind_at);

CREATE TABLE chat_messages (
	id SERIAL NOT NULL,
	chat_id INTEGER NOT NULL,
	role VARCHAR(5) NOT NULL,
	content TEXT NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(chat_id) REFERENCES chats (id) ON DELETE CASCADE
);
CREATE INDEX ix_chat_messages_chat_id ON chat_messages (chat_id);

CREATE TABLE goals (
	title VARCHAR(300) NOT NULL,
	description TEXT NOT NULL,
	target_date DATE,
	progress INTEGER NOT NULL,
	collection_id INTEGER,
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(collection_id) REFERENCES collections (id) ON DELETE SET NULL
);
CREATE INDEX ix_goals_collection_id ON goals (collection_id);

CREATE TABLE habit_logs (
	id SERIAL NOT NULL,
	habit_id INTEGER NOT NULL,
	day DATE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (habit_id, day),
	FOREIGN KEY(habit_id) REFERENCES habits (id) ON DELETE CASCADE
);
CREATE INDEX ix_habit_logs_habit_id ON habit_logs (habit_id);

CREATE TABLE links (
	title VARCHAR(200) NOT NULL,
	url VARCHAR(2000) NOT NULL,
	collection_id INTEGER,
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(collection_id) REFERENCES collections (id) ON DELETE SET NULL
);
CREATE INDEX ix_links_collection_id ON links (collection_id);

CREATE TABLE notes (
	title VARCHAR(300) NOT NULL,
	content TEXT NOT NULL,
	tags VARCHAR(300) NOT NULL,
	pinned BOOLEAN NOT NULL,
	archived BOOLEAN NOT NULL,
	collection_id INTEGER,
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(collection_id) REFERENCES collections (id) ON DELETE SET NULL
);
CREATE INDEX ix_notes_collection_id ON notes (collection_id);

CREATE TABLE tasks (
	title VARCHAR(300) NOT NULL,
	description TEXT NOT NULL,
	done BOOLEAN NOT NULL,
	priority INTEGER NOT NULL,
	due_date DATE,
	repeat VARCHAR(10) NOT NULL,
	anchor_day INTEGER,
	spawned_next BOOLEAN NOT NULL,
	completed_at TIMESTAMP WITHOUT TIME ZONE,
	collection_id INTEGER,
	id SERIAL NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(collection_id) REFERENCES collections (id) ON DELETE SET NULL
);
CREATE INDEX ix_tasks_collection_id ON tasks (collection_id);
CREATE INDEX ix_tasks_done ON tasks (done);
CREATE INDEX ix_tasks_due_date ON tasks (due_date);
