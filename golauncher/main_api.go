package main

import "time"

func worldsWithSaves(a *App, ws []World) map[int]bool {
	a.mu.Lock()
	root := a.root
	a.mu.Unlock()
	worldCache.Lock()
	defer worldCache.Unlock()
	if worldCache.data != nil && time.Since(worldCache.t) < 4*time.Second && len(worldCache.data) == len(ws) {
		return worldCache.data
	}
	m := map[int]bool{}
	for _, w := range ws {
		if root != "" {
			saves, err := worldSaveFiles(root, w.Slot)
			m[w.Slot] = err != nil || len(saves) > 0
		}
	}
	worldCache.data, worldCache.t = m, time.Now()
	return m
}
