-- 3D tavern chess rules engine (extracted from main.lua).
return (function()
  local C, games = {}, {}
  local KNIGHT = {{1, 2}, {2, 1}, {2, -1}, {1, -2}, {-1, -2}, {-2, -1}, {-2, 1}, {-1, 2}}
  local ROOK = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}}
  local BISHOP = {{1, 1}, {1, -1}, {-1, 1}, {-1, -1}}
  local ALL = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}}
  local floor = math.floor

  local function at(b, x, y) if x >= 0 and x < 8 and y >= 0 and y < 8 then return b[x + 8 * y] end end
  -- side 0 white, 1 black
  local function mine(p, side) return p > 0 and floor((p - 1) / 6) == side end

  local function attacked(b, sq, by)
    local x, y, base = sq % 8, floor(sq / 8), 6 * by
    local back = by == 0 and -1 or 1
    if at(b, x - 1, y + back) == base + 1 or at(b, x + 1, y + back) == base + 1 then return true end
    for _, d in ipairs(KNIGHT) do if at(b, x + d[1], y + d[2]) == base + 2 then return true end end
    for _, d in ipairs(ALL) do if at(b, x + d[1], y + d[2]) == base + 6 then return true end end
    local function line(dirs, piece)
      for _, d in ipairs(dirs) do
        local i, j = x + d[1], y + d[2]
        local p = at(b, i, j)
        while p == 0 do i, j = i + d[1], j + d[2]; p = at(b, i, j) end
        if p == base + piece or p == base + 5 then return true end
      end
    end
    return line(ROOK, 4) or line(BISHOP, 3) or false
  end

  local function in_check(g, side)
    for sq = 0, 63 do if g.b[sq] == 6 + 6 * side then return attacked(g.b, sq, 1 - side) end end
    return false
  end

  -- Plays without asking. Returns what is needed to take it back.
  local function play(g, from, to, promo)
    local b, side = g.b, g.turn
    local p, taken, base = b[from], b[to], 6 * side
    local undo = {from = from, to = to, p = p, taken = taken, ep = g.ep, castle = {g.castle[1], g.castle[2], g.castle[3], g.castle[4]}, half = g.half}
    b[from], b[to] = 0, p
    g.half = g.half + 1
    if taken > 0 then g.half = 0 end
    local ep = g.ep
    g.ep = nil
    if p == base + 1 then
      g.half = 0
      if to == ep then
        undo.ep_at = side == 0 and to - 8 or to + 8
        undo.ep_p = b[undo.ep_at]
        b[undo.ep_at] = 0
      end
      if to - from == 16 then g.ep = from + 8 elseif from - to == 16 then g.ep = from - 8 end
      if to >= 56 or to < 8 then b[to] = base + promo end
    elseif p == base + 6 then
      if to - from == 2 then b[to + 1], b[to - 1], undo.rook = 0, base + 4, {to + 1, to - 1}
      elseif from - to == 2 then b[to - 2], b[to + 1], undo.rook = 0, base + 4, {to - 2, to + 1} end
      g.castle[1 + 2 * side], g.castle[2 + 2 * side] = false, false
    end
    for corner, right in pairs({[7] = 1, [0] = 2, [63] = 3, [56] = 4}) do
      if from == corner or to == corner then g.castle[right] = false end
    end
    g.turn = 1 - side
    return undo
  end

  local function take_back(g, u)
    local b = g.b
    g.turn = 1 - g.turn
    b[u.from], b[u.to] = u.p, u.taken
    if u.ep_at then b[u.ep_at] = u.ep_p end
    if u.rook then b[u.rook[1]], b[u.rook[2]] = 4 + 6 * g.turn, 0 end
    g.ep, g.castle, g.half = u.ep, u.castle, u.half
  end

  local function legal(g)
    local b, side, list = g.b, g.turn, {}
    local base = 6 * side
    local function try(from, to)
      local u = play(g, from, to, 5)
      if not in_check(g, side) then list[#list + 1] = {from, to} end
      take_back(g, u)
    end
    for from = 0, 63 do
      local p = b[from]
      if mine(p, side) then
        local kind, x, y = p - base, from % 8, floor(from / 8)
        if kind == 1 then
          local up = side == 0 and 1 or -1
          if at(b, x, y + up) == 0 then
            try(from, from + 8 * up)
            if y == (side == 0 and 1 or 6) and b[from + 16 * up] == 0 then try(from, from + 16 * up) end
          end
          for dx = -1, 1, 2 do
            local q = at(b, x + dx, y + up)
            if q then
              local to = x + dx + 8 * (y + up)
              if mine(q, 1 - side) or (q == 0 and to == g.ep) then try(from, to) end
            end
          end
        elseif kind == 2 or kind == 6 then
          for _, d in ipairs(kind == 2 and KNIGHT or ALL) do
            local q = at(b, x + d[1], y + d[2])
            if q and not mine(q, side) then try(from, x + d[1] + 8 * (y + d[2])) end
          end
          if kind == 6 and not attacked(b, from, 1 - side) then
            if g.castle[1 + 2 * side] and b[from + 1] == 0 and b[from + 2] == 0 and not attacked(b, from + 1, 1 - side) then try(from, from + 2) end
            if g.castle[2 + 2 * side] and b[from - 1] == 0 and b[from - 2] == 0 and b[from - 3] == 0 and not attacked(b, from - 1, 1 - side) then try(from, from - 2) end
          end
        else
          for _, d in ipairs(kind == 3 and BISHOP or kind == 4 and ROOK or ALL) do
            local i, j = x + d[1], y + d[2]
            local q = at(b, i, j)
            while q do
              if mine(q, side) then break end
              try(from, i + 8 * j)
              if q > 0 then break end
              i, j = i + d[1], j + d[2]
              q = at(b, i, j)
            end
          end
        end
      end
    end
    return list
  end

  -- The same position: the same men, the same side to move, the same rights. En passant counts only if somebody can take.
  local function key(g)
    local k = {}
    for sq = 0, 63 do k[#k + 1] = string.char(65 + g.b[sq]) end
    for i = 1, 4 do k[#k + 1] = g.castle[i] and "y" or "n" end
    local ep = "-"
    if g.ep then
      for _, m in ipairs(g.moves) do if m[2] == g.ep and g.b[m[1]] == 1 + 6 * g.turn then ep = tostring(g.ep) end end
    end
    return table.concat(k) .. g.turn .. ep
  end

  local function too_few(b)
    local light, bishops = 0, {}
    for sq = 0, 63 do
      local kind = (b[sq] - 1) % 6 + 1
      if b[sq] > 0 and kind ~= 6 then
        if kind == 1 or kind == 4 or kind == 5 then return false end
        light = light + 1
        if kind == 3 then bishops[#bishops + 1] = (sq % 8 + floor(sq / 8)) % 2 end
      end
    end
    if light <= 1 then return true end
    if #bishops < light then return false end
    for _, colour in ipairs(bishops) do if colour ~= bishops[1] then return false end end
    return true
  end

  -- 0 goes on, 1 check, 2 mate, 3 stalemate, 4 three times, 5 fifty moves, 6 nobody can win
  local function judge(g)
    g.moves = legal(g)
    local check = in_check(g, g.turn)
    local k = key(g)
    g.seen[k] = (g.seen[k] or 0) + 1
    if #g.moves == 0 then g.state = check and 2 or 3
    elseif too_few(g.b) then g.state = 6
    elseif g.seen[k] >= 3 then g.state = 4
    elseif g.half >= 100 then g.state = 5
    else g.state = check and 1 or 0 end
  end

  function C.setup(t, fen) -- fen: only the tests use it
    local g = {b = {}, turn = 0, castle = {false, false, false, false}, half = 0, seen = {}, last = {64, 64}}
    for sq = 0, 63 do g.b[sq] = 0 end
    local men, turn, rights, ep = (fen or "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"):match("^(%S+) (%S+) (%S+) (%S+)")
    local x, y = 0, 7
    for c in men:gmatch(".") do
      if c == "/" then x, y = 0, y - 1
      elseif c:match("%d") then x = x + tonumber(c)
      else
        local kind = ("pnbrqk"):find(c:lower(), 1, true)
        g.b[x + 8 * y] = kind + (c == c:lower() and 6 or 0)
        x = x + 1
      end
    end
    g.turn = turn == "w" and 0 or 1
    for i, c in ipairs({"K", "Q", "k", "q"}) do g.castle[i] = rights:find(c, 1, true) ~= nil end
    if ep ~= "-" then g.ep = ep:byte(1) - 97 + 8 * (ep:byte(2) - 49) end
    games[t] = g
    judge(g)
    return 1
  end

  function C.free(t) games[t] = nil; return 1 end

  function C.move(t, from, to, promo)
    local g = games[t]
    if not g or g.state > 1 then return 0 end
    if promo < 2 or promo > 5 then promo = 5 end
    for _, m in ipairs(g.moves) do
      if m[1] == from and m[2] == to then
        play(g, from, to, promo)
        g.last = {from, to}
        judge(g)
        return 1
      end
    end
    return 0
  end

  -- whose turn, how it stands, the last move, how many moves he has
  function C.info(t)
    local g = games[t]
    if not g then return -1, 0, 64, 64, 0 end
    return g.turn, g.state, g.last[1], g.last[2], g.state > 1 and 0 or #g.moves
  end

  function C.word(t, k) -- six squares in 24 bits
    local g, value = games[t], 0
    if not g then return 0 end
    for i = 5, 0, -1 do value = value * 16 + (g.b[6 * k + i] or 0) end
    return value
  end

  function C.choice(t, k)
    local g = games[t]
    local m = g and g.moves[k + 1]
    return m and m[1] + 64 * m[2] or 0
  end

  function C.count(t, depth) -- perft, only the tests use it
    local function walk(g, left)
      if left == 0 then return 1 end
      local n = 0
      for _, m in ipairs(legal(g)) do
        local pawn = g.b[m[1]] == 1 + 6 * g.turn and (m[2] >= 56 or m[2] < 8)
        for promo = pawn and 2 or 5, 5 do
          local u = play(g, m[1], m[2], promo)
          n = n + walk(g, left - 1)
          take_back(g, u)
        end
      end
      return n
    end
    return walk(games[t], depth)
  end
  return C
end)()
