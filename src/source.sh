
export sargon_prg="vic20-sargon-ii-chess/PRG/SargonII-2000.prg"

export monitor_port="6510"
export monitor_host="127.0.0.1"
export monitor_address="ip4://$monitor_host:$monitor_port"

# unprintable character codes for sending to keyboard buffer
export CHR_F1='\\x85'
export CHR_RETURN='\\x0d'
export CHR_CURSOR_RIGHT='\\x1d'
export CHR_CURSOR_DOWN='\\x11'

export VICE_SRC_SVN="$HOME/src/other/vice-emu-sourceforge-svn/vice-emu-code/vice"
export VICE_SRC_GH="$HOME/src/other/github.com/drfiemost/vice-emu/"
# override to use a different build, e.g. XVIC=xvic
export XVIC="${XVIC:-$VICE_SRC_SVN/install/bin/xvic}"



function kill_xvic() {
  killall xvic
}

# sends args as monitor command, results to stdout
function vmon() {
  echo "$*" | nc $monitor_host $monitor_port
}

# sends args as keys
function send_keys() {
  vmon "keybuf $*"
}

function screenshot() {
  vmon "screenshot \"$1\" 2"
}

# dumps memory to file $1
function dump_mem() {
  vmon "s \"$1\" 0 0000 ffff"
}

# fancy dump
function dump_mem_wait() {
  sleep 5
  screenshot "$1.png"
  vmon "screen " >"$1.scr.txt"
  dump_mem "$1"
  hexdump -vC "$1" > "$1.hex"
  sleep 5
}

function centre_sargon() {
  shift_right=$(printf "%0.s$CHR_CURSOR_RIGHT" {1..7})
  shift_down=$(printf "%0.s$CHR_CURSOR_DOWN" {1..10})
  send_keys "${shift_right}${shift_down}"
}

# read memory locations holding human colour and current turn colour
# if they are the same, it's the computer's turn
function is_human_turn() {
  human_current=$( echo "m 15 16" | nc $monitor_host $monitor_port | head -n 1 | cut -c 20,21,23,24)
  human=${human_current[1,2]}
  current=${human_current[3,4]}
  if [[ "$human" == "$current" ]]; then
    return 1
  else
    return 0
  fi
}

# polled fast: a quick reply could otherwise flip the turn back unseen
TURN_TAKEN_POLL_SECONDS=0.25
TURN_TAKEN_TIMEOUT_SECONDS=10
COMPUTER_POLL_SECONDS=5
COMPUTER_TIMEOUT_SECONDS=250

# polls until is_human_turn returns $1 (0 human, 1 computer), fails after $3 seconds polling every $2
function await_turn() {
  local deadline=$(( SECONDS + $3 ))
  until is_human_turn; [[ $? == $1 ]]; do
    (( SECONDS >= deadline )) && echo "turn not reached in $3s" >&2 && return 1
    sleep $2
  done
}

# call right after a move: waits for the turn to flip to the computer, then back to the human
function await_computer() {
  echo waiting for computer to take its turn
  await_turn 1 $TURN_TAKEN_POLL_SECONDS $TURN_TAKEN_TIMEOUT_SECONDS || return
  echo waiting for computer to move
  await_turn 0 $COMPUTER_POLL_SECONDS $COMPUTER_TIMEOUT_SECONDS
}
