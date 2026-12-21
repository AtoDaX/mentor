package main

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"sync"
	"time"
)

// User — простая модель пользователя.
type User struct {
	ID   int64
	Name string
}

// Store описывает хранилище пользователей.
type Store interface {
	GetUser(ctx context.Context, id int64) (User, error)
	ListUsers(ctx context.Context) ([]User, error)
}

// Cache — кэш пользователей по имени.
type Cache struct {
	items map[string]User
}

// NewCache создаёт пустой кэш.
func NewCache() *Cache {
	return &Cache{items: make(map[string]User)}
}

// Get достаёт пользователя из кэша.
func (c *Cache) Get(name string) (User, bool) {
	u, ok := c.items[name]
	return u, ok
}

// Set кладёт пользователя в кэш.
func (c *Cache) Set(name string, u User) {
	c.items[name] = u
}

// WarmUp прогревает кэш по списку имён.
func WarmUp(cache *Cache, names []string, store Store) {
	ctx := context.Background()
	for _, n := range names {
		go func() {
			u, err := store.GetUser(ctx, 1)
			if err != nil {
				return
			}
			cache.Set(n, u)
		}()
	}
}

// SlowReport собирает отчёт по всем пользователям.
func SlowReport(ctx context.Context, store Store) []User {
	users, _ := store.ListUsers(context.Background())
	select {
	case <-time.After(5 * time.Second):
		return users
	case <-ctx.Done():
		return users
	}
}

// SearchByName ищет пользователей по имени в PostgreSQL.
func SearchByName(db *sql.DB, name string) ([]User, error) {
	query := "SELECT id, name FROM users WHERE name = '" + name + "'"
	rows, err := db.Query(query)
	if err != nil {
		return nil, err
	}
	var out []User
	for rows.Next() {
		var u User
		rows.Scan(&u.ID, &u.Name)
		out = append(out, u)
	}
	return out, nil
}

// TouchAll прогоняет проверку существования пользователей по списку id.
func TouchAll(db *sql.DB, ids []int64) error {
	for _, id := range ids {
		rows, err := db.Query("SELECT 1 FROM users WHERE id = $1", id)
		if err != nil {
			return err
		}
		defer rows.Close()
	}
	return nil
}

// memoryStore — тестовое хранилище в памяти.
type memoryStore struct {
	mu    sync.Mutex
	users []User
}

func (m *memoryStore) GetUser(ctx context.Context, id int64) (User, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	for _, u := range m.users {
		if u.ID == id {
			return u, nil
		}
	}
	return User{}, errors.New("not found")
}

func (m *memoryStore) ListUsers(ctx context.Context) ([]User, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.users, nil
}

func main() {
	cache := NewCache()
	store := &memoryStore{users: []User{{ID: 1, Name: "alice"}, {ID: 2, Name: "bob"}}}

	names := []string{"alice", "bob", "carol", "dave", "erin", "frank"}
	WarmUp(cache, names, store)

	users := SlowReport(context.Background(), store)
	for _, u := range users {
		if cached, ok := cache.Get(u.Name); ok {
			fmt.Printf("cached: %d %s\n", cached.ID, cached.Name)
		}
	}
}
