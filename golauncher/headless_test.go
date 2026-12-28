package main

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"net"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestDirectUDPGatewayAuthAndPing(t *testing.T) {
	gw, err := newDirectUDPGateway("127.0.0.1:0", "secret-token-123", 2)
	if err != nil {
		t.Fatalf("newDirectUDPGateway: %v", err)
	}
	defer gw.Close()

	client, err := net.Dial("udp", gw.addr())
	if err != nil {
		t.Fatalf("dial udp: %v", err)
	}
	defer client.Close()
	_ = client.SetDeadline(time.Now().Add(2 * time.Second))

	sendAuth := func(tok string) byte {
		pkt := make([]byte, 3+len(tok))
		pkt[0] = directPktAuth
		binary.BigEndian.PutUint16(pkt[1:3], uint16(len(tok)))
		copy(pkt[3:], tok)
		if _, err := client.Write(pkt); err != nil {
			t.Fatalf("write auth: %v", err)
		}
		resp := make([]byte, 8)
		n, err := client.Read(resp)
		if err != nil || n != 1 {
			t.Fatalf("read auth resp: n=%d err=%v", n, err)
		}
		return resp[0]
	}

	if got := sendAuth("wrong-token"); got != directPktAuthBad {
		t.Fatalf("expected auth rejection, got %d", got)
	}
	if got := sendAuth("secret-token-123"); got != directPktAuthOK {
		t.Fatalf("expected auth success, got %d", got)
	}
	if got := gw.activeClients(); got != 1 {
		t.Fatalf("expected 1 active client, got %d", got)
	}
	if _, err := client.Write([]byte{directPktPing}); err != nil {
		t.Fatalf("write ping: %v", err)
	}
	pong := make([]byte, 4)
	n, err := client.Read(pong)
	if err != nil || n != 1 || pong[0] != directPktPong {
		t.Fatalf("expected pong, got n=%d byte=%v err=%v", n, pong[:n], err)
	}
}

func TestHeadlessHealthAndAdminAuth(t *testing.T) {
	dir := t.TempDir()
	st := &headlessState{
		startedAt:  time.Now(),
		storageDir: dir,
		worldID:    "test-world",
		adminToken: "admin-secret",
		sceneSlots: 6,
	}
	srv := httptest.NewServer(st.handler())
	defer srv.Close()

	resp, err := http.Get(srv.URL + "/healthz")
	if err != nil {
		t.Fatalf("GET /healthz: %v", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("healthz status=%d", resp.StatusCode)
	}
	var payload map[string]any
	if err := json.NewDecoder(resp.Body).Decode(&payload); err != nil {
		t.Fatalf("decode healthz: %v", err)
	}
	if payload["world_id"] != "test-world" || payload["status"] != "ok" {
		t.Fatalf("unexpected healthz payload: %v", payload)
	}

	// Unauthenticated admin request must fail
	req, _ := http.NewRequest(http.MethodPost, srv.URL+"/admin/save", bytes.NewReader(nil))
	r1, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("POST /admin/save unauth: %v", err)
	}
	r1.Body.Close()
	if r1.StatusCode != http.StatusUnauthorized {
		t.Fatalf("expected 401, got %d", r1.StatusCode)
	}

	// Authenticated save writes coop_cmd.txt
	req2, _ := http.NewRequest(http.MethodPost, srv.URL+"/admin/save", bytes.NewReader(nil))
	req2.Header.Set("Authorization", "Bearer admin-secret")
	r2, err := http.DefaultClient.Do(req2)
	if err != nil {
		t.Fatalf("POST /admin/save auth: %v", err)
	}
	r2.Body.Close()
	if r2.StatusCode != http.StatusOK {
		t.Fatalf("expected 200, got %d", r2.StatusCode)
	}
	cmd, err := readCoopCmd(dir)
	if err != nil || cmd != "save" {
		t.Fatalf("expected coop_cmd 'save', got %q (err=%v)", cmd, err)
	}
}
