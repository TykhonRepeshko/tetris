"use strict";

// The board is 10 blocks wide and 20 blocks tall, just like classic Tetris.
const COLS = 10;
const ROWS = 20;
const BLOCK = 30;
const COLORS = [null, "#35d9ff", "#ffd84a", "#9a72ff", "#59e66f", "#ff5578", "#4d83ff", "#ff9b42"];
const SHAPES = {
  I: [[0,0,0,0],[1,1,1,1],[0,0,0,0],[0,0,0,0]],
  O: [[2,2],[2,2]],
  T: [[0,3,0],[3,3,3],[0,0,0]],
  S: [[0,4,4],[4,4,0],[0,0,0]],
  Z: [[5,5,0],[0,5,5],[0,0,0]],
  J: [[6,0,0],[6,6,6],[0,0,0]],
  L: [[0,0,7],[7,7,7],[0,0,0]],
};

const canvas = document.querySelector("#board");
const context = canvas.getContext("2d");
const nextContext = document.querySelector("#next").getContext("2d");
const overlay = document.querySelector("#overlay");
const title = document.querySelector("#overlay-title");
const startButton = document.querySelector("#start-button");
const authActions = document.querySelector("#auth-actions");
const scoreElement = document.querySelector("#score");
const linesElement = document.querySelector("#lines");
const levelElement = document.querySelector("#level");
const mobileScoreElement = document.querySelector("#mobile-score");
const mobileLinesElement = document.querySelector("#mobile-lines");
const mobileLevelElement = document.querySelector("#mobile-level");
const ghostToggle = document.querySelector("#ghost-toggle");
const modeLabel = document.querySelector("#mode-label");
const touchButtons = document.querySelectorAll(".touch-button");

let board, piece, nextPiece, bag, score, lines, level;
let lastTime = 0;
let dropCounter = 0;
let running = false;
let paused = false;
let clearingLines = false;
let clearingRows = [];
let clearingStartedAt = 0;
let animationId = null;
let needsRedraw = true;
let ghostEnabled = false;

function emptyBoard() {
  return Array.from({ length: ROWS }, () => Array(COLS).fill(0));
}

// A shuffled bag guarantees that all seven pieces appear before any repeats.
function refillBag() {
  bag = Object.keys(SHAPES);
  for (let i = bag.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [bag[i], bag[j]] = [bag[j], bag[i]];
  }
}

function takePiece() {
  if (!bag || bag.length === 0) refillBag();
  const matrix = SHAPES[bag.pop()].map(row => [...row]);
  return { matrix, x: Math.floor((COLS - matrix[0].length) / 2), y: -1 };
}

function collides(testPiece, offsetX = 0, offsetY = 0, matrix = testPiece.matrix) {
  for (let y = 0; y < matrix.length; y++) {
    for (let x = 0; x < matrix[y].length; x++) {
      if (!matrix[y][x]) continue;
      const boardX = testPiece.x + x + offsetX;
      const boardY = testPiece.y + y + offsetY;
      if (boardX < 0 || boardX >= COLS || boardY >= ROWS) return true;
      if (boardY >= 0 && board[boardY][boardX]) return true;
    }
  }
  return false;
}

function mergePiece() {
  piece.matrix.forEach((row, y) => row.forEach((value, x) => {
    if (value && piece.y + y >= 0) board[piece.y + y][piece.x + x] = value;
  }));
  needsRedraw = true;
}

function clearLines() {
  return board.reduce((rows, row, index) => {
    if (row.every(Boolean)) rows.push(index);
    return rows;
  }, []);
}

function lockPiece() {
  mergePiece();
  clearingRows = clearLines();

  if (clearingRows.length) {
    // Freeze the piece briefly while completed rows flash on the board.
    clearingLines = true;
    clearingStartedAt = performance.now();
    setTimeout(removeCompletedLines, 520);
    return;
  }

  spawnNextPiece();
}

function removeCompletedLines() {
  const cleared = clearingRows.length;
  board = board.filter((_, index) => !clearingRows.includes(index));
  while (board.length < ROWS) board.unshift(Array(COLS).fill(0));

  // Standard scoring gives a much larger reward for clearing four lines.
  score += [0, 100, 300, 500, 800][cleared] * level;
  lines += cleared;
  level = Math.floor(lines / 10) + 1;
  clearingRows = [];
  clearingLines = false;
  needsRedraw = true;
  updateStats();
  spawnNextPiece();
}

function spawnNextPiece() {
  piece = nextPiece;
  nextPiece = takePiece();
  needsRedraw = true;
  drawNext();
  if (collides(piece)) finishGame();
}

function moveDown(manual = false) {
  if (!collides(piece, 0, 1)) {
    piece.y++;
    if (manual) score++;
  } else {
    lockPiece();
  }
  needsRedraw = true;
  dropCounter = 0;
  updateStats();
}

function rotate() {
  const rotated = piece.matrix[0].map((_, i) => piece.matrix.map(row => row[i]).reverse());
  // Try small horizontal wall kicks so rotations work next to a wall.
  for (const kick of [0, -1, 1, -2, 2]) {
    if (!collides(piece, kick, 0, rotated)) {
      piece.x += kick;
      piece.matrix = rotated;
      needsRedraw = true;
      return;
    }
  }
}

function hardDrop() {
  let distance = 0;
  while (!collides(piece, 0, 1)) { piece.y++; distance++; }
  score += distance * 2;
  lockPiece();
  needsRedraw = true;
  updateStats();
}

function drawBlock(target, x, y, colorIndex, size = BLOCK) {
  target.fillStyle = COLORS[colorIndex];
  target.fillRect(x * size + 1, y * size + 1, size - 2, size - 2);
  target.fillStyle = "#ffffff33";
  target.fillRect(x * size + 3, y * size + 3, size - 6, 3);
}

function ghostYPosition() {
  // Move an imaginary copy down until the next row would cause a collision.
  let landingY = piece.y;
  while (!collides({ ...piece, y: landingY }, 0, 1)) landingY++;
  return landingY;
}

function drawGhost() {
  const landingY = ghostYPosition();
  if (landingY === piece.y) return;
  // Draw the same matrix at the calculated landing row with low opacity.
  context.save();
  context.globalAlpha = 0.35;
  context.strokeStyle = COLORS[piece.matrix.flat().find(Boolean)];
  context.lineWidth = 2;
  piece.matrix.forEach((row, y) => row.forEach((value, x) => {
    if (!value || landingY + y < 0) return;
    context.fillStyle = COLORS[value];
    context.fillRect((piece.x + x) * BLOCK + 6, (landingY + y) * BLOCK + 6, BLOCK - 12, BLOCK - 12);
    context.strokeRect((piece.x + x) * BLOCK + 3, (landingY + y) * BLOCK + 3, BLOCK - 6, BLOCK - 6);
  }));
  context.restore();
}

function draw() {
  context.fillStyle = "#080b14";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.strokeStyle = "#171b2b";
  for (let x = 0; x <= COLS; x++) { context.beginPath(); context.moveTo(x*BLOCK,0); context.lineTo(x*BLOCK,canvas.height); context.stroke(); }
  for (let y = 0; y <= ROWS; y++) { context.beginPath(); context.moveTo(0,y*BLOCK); context.lineTo(canvas.width,y*BLOCK); context.stroke(); }
  board.forEach((row, y) => row.forEach((value, x) => value && drawBlock(context, x, y, value)));
  // Show one clear blink before removing completed rows.
  const blinkTime = performance.now() - clearingStartedAt;
  const blinkIsVisible = blinkTime < 150 || blinkTime >= 300;
  if (blinkIsVisible) {
    clearingRows.forEach(y => {
      context.fillStyle = "#ffffffd9";
      context.fillRect(0, y * BLOCK + 3, canvas.width, BLOCK - 6);
    });
  }
  if (ghostEnabled && !clearingLines) drawGhost();
  piece.matrix.forEach((row, y) => row.forEach((value, x) => {
    if (value && piece.y + y >= 0) drawBlock(context, piece.x + x, piece.y + y, value);
  }));
  needsRedraw = false;
}

function drawNext() {
  nextContext.clearRect(0, 0, 120, 120);
  const size = 24;
  const offsetX = (5 - nextPiece.matrix[0].length) / 2;
  const offsetY = (5 - nextPiece.matrix.length) / 2;
  nextPiece.matrix.forEach((row, y) => row.forEach((value, x) => {
    if (value) drawBlock(nextContext, x + offsetX, y + offsetY, value, size);
  }));
}

function updateStats() {
  scoreElement.textContent = score;
  linesElement.textContent = lines;
  levelElement.textContent = level;
  mobileScoreElement.textContent = score;
  mobileLinesElement.textContent = lines;
  mobileLevelElement.textContent = level;
}

function gameLoop(time = 0) {
  if (!running) return;
  const delta = time - lastTime;
  lastTime = time;
  if (!paused) {
    dropCounter += delta;
    const dropInterval = Math.max(90, 700 - (level - 1) * 65);
    if (dropCounter > dropInterval && !clearingLines) moveDown();
    // Completed rows blink briefly; otherwise redraw only after a state change.
    if (needsRedraw || clearingLines) draw();
  }
  animationId = requestAnimationFrame(gameLoop);
}

function showAuthRequired(message = "Sign in or create an account to keep playing.") {
  running = false;
  title.textContent = message;
  startButton.classList.add("hidden");
  authActions.classList.remove("hidden");
  overlay.classList.remove("hidden");
}

async function startGame() {
  startButton.disabled = true;
  try {
    const response = await fetch("/api/game/start", { method: "POST" });
    const result = await response.json();
    if (!response.ok) {
      if (result.auth_required) showAuthRequired(result.error);
      return;
    }
  } catch (error) {
    title.textContent = "Could not start the game. Please try again.";
    console.error("Could not start the game:", error);
    return;
  } finally {
    startButton.disabled = false;
  }

  if (animationId) cancelAnimationFrame(animationId);
  ghostEnabled = ghostToggle.checked;
  ghostToggle.disabled = true;
  board = emptyBoard(); bag = []; score = 0; lines = 0; level = 1;
  clearingLines = false; clearingRows = []; clearingStartedAt = 0;
  piece = takePiece(); nextPiece = takePiece();
  running = true; paused = false; lastTime = performance.now(); dropCounter = 0;
  needsRedraw = true;
  overlay.classList.add("hidden");
  startButton.classList.remove("hidden");
  authActions.classList.add("hidden");
  updateStats(); drawNext(); draw();
  animationId = requestAnimationFrame(gameLoop);
}

async function finishGame() {
  running = false;
  cancelAnimationFrame(animationId);
  title.textContent = `Game over — ${score} points`;
  startButton.textContent = "Play again";
  ghostToggle.disabled = false;
  overlay.classList.remove("hidden");
  try {
    const response = await fetch("/api/scores", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ score, lines, level, ghost_enabled: ghostEnabled }),
    });
    const result = await response.json();
    if (result.auth_required) {
      showAuthRequired(`Game over — ${score} points. Create an account or sign in to keep playing.`);
    }
  } catch (error) {
    console.error("Could not save the score:", error);
  }
}

function togglePause() {
  if (!running || clearingLines) return;
  paused = !paused;
  title.textContent = "Paused";
  overlay.classList.toggle("hidden", !paused);
  startButton.style.display = paused ? "none" : "block";
  if (!paused) lastTime = performance.now();
}

function performAction(action) {
  if (!running || paused || clearingLines) return;
  if (action === "left" && !collides(piece, -1)) piece.x--;
  if (action === "right" && !collides(piece, 1)) piece.x++;
  if (action === "down") moveDown(true);
  if (action === "rotate") rotate();
  if (action === "hard-drop") hardDrop();
  needsRedraw = true;
  draw();
}

document.addEventListener("keydown", event => {
  if (!running || clearingLines) return;
  if (event.code === "KeyP") {
    togglePause();
    return;
  }
  if (paused) return;
  if (["ArrowLeft","ArrowRight","ArrowDown","ArrowUp","Space"].includes(event.code)) event.preventDefault();
  if (event.code === "ArrowLeft" && !collides(piece, -1)) {
    piece.x--;
    needsRedraw = true;
  }
  if (event.code === "ArrowRight" && !collides(piece, 1)) {
    piece.x++;
    needsRedraw = true;
  }
  if (event.code === "ArrowDown") moveDown(true);
  if (event.code === "ArrowUp") rotate();
  if (event.code === "Space") hardDrop();
  if (needsRedraw) draw();
});

ghostToggle.addEventListener("change", () => {
  modeLabel.textContent = ghostToggle.checked ? "Ghost on" : "Classic";
});

touchButtons.forEach(button => {
  let repeatTimer = null;
  let repeatDelay = null;
  const action = button.dataset.action;

  const stopRepeating = () => {
    clearTimeout(repeatDelay);
    clearInterval(repeatTimer);
    repeatDelay = null;
    repeatTimer = null;
    button.classList.remove("pressed");
  };

  button.addEventListener("pointerdown", event => {
    event.preventDefault();
    button.setPointerCapture(event.pointerId);
    button.classList.add("pressed");
    if (action === "pause") togglePause();
    else performAction(action);
    if (["left", "right", "down"].includes(action)) {
      repeatDelay = setTimeout(() => {
        repeatTimer = setInterval(() => performAction(action), 80);
      }, 220);
    }
  });
  button.addEventListener("pointerup", stopRepeating);
  button.addEventListener("pointercancel", stopRepeating);
  button.addEventListener("lostpointercapture", stopRepeating);
  button.addEventListener("click", event => {
    if (event.detail !== 0) return;
    if (action === "pause") togglePause();
    else performAction(action);
  });
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden || !running || paused) return;
  // Ignore the time spent in another tab so the piece does not jump on return.
  lastTime = performance.now();
  dropCounter = 0;
  needsRedraw = true;
});

// Clicking the dark pause overlay resumes the current game.
overlay.addEventListener("click", event => {
  if (paused && event.target !== startButton) {
    paused = false;
    overlay.classList.add("hidden");
    startButton.style.display = "block";
    lastTime = performance.now();
  }
});
startButton.addEventListener("click", startGame);
