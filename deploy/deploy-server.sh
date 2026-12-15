#!/bin/bash
# Deploys quiz-bot-python to a Debian server as the irc-quiz systemd service,
# running as the sudo-capable user quizbot. Safe to re-run for updates: the
# server's databases and on/off switch are never overwritten.
#
# Usage: [SSH_KEY=~/.ssh/key] deploy/deploy-server.sh <server-ip-or-ssh-alias> [public-key-for-quizbot.pub]
#   SSH_KEY: key to log in as root with, when no ~/.ssh/config entry names it.
set -euo pipefail

readonly BOT_USER=quizbot
readonly BOT_DIR=/home/$BOT_USER/quiz-bot-python
readonly SERVICE_NAME=irc-quiz
readonly PROJECT_DIR=$(cd "$(dirname "$0")/.." && pwd)
# State the bot keeps on the server: seeded on the first deploy, then left alone.
readonly SERVER_STATE_FILES=(quiz_ranking.sqlite quiz_questions.sqlite onoff.conf)
readonly NOT_DEPLOYED=(.git/ .github/ __pycache__/ tests/ deploy/ logs/ '*.log' '*.example.sqlite')

main() {
    [[ $# -ge 1 ]] || { echo "Usage: $0 <server-ip> [public-key.pub]" >&2; exit 1; }
    local server=$1
    local public_key_file=${2:-}

    open_shared_connection "$server"
    install_packages
    create_bot_user
    set_bot_user_password_if_missing
    [[ -z $public_key_file ]] || authorize_ssh_key "$public_key_file"
    copy_bot
    install_service
    show_service_status
}

# One SSH master connection, so the root password is typed only once.
open_shared_connection() {
    local server=$1
    CONTROL_DIR=$(mktemp -d)
    trap close_shared_connection EXIT
    # IdentitiesOnly stops ssh offering every agent key ("Too many authentication failures").
    SSH_OPTIONS=(-o ControlMaster=auto -o "ControlPath=$CONTROL_DIR/%C" -o ControlPersist=10m
                 -o IdentitiesOnly=yes)
    [[ -z ${SSH_KEY:-} ]] || SSH_OPTIONS+=(-i "$SSH_KEY")
    REMOTE=root@$server
    ssh "${SSH_OPTIONS[@]}" "$REMOTE" true
}

close_shared_connection() {
    ssh "${SSH_OPTIONS[@]}" -O exit "$REMOTE" 2>/dev/null || true
    rm -rf "$CONTROL_DIR"
}

# Runs a bash script on the server as root, passing the remaining arguments to it.
run_as_root() {
    local script=$1
    shift
    ssh "${SSH_OPTIONS[@]}" "$REMOTE" "bash -s -- $(printf '%q ' "$@")" <<< "$script"
}

install_packages() {
    echo "==> Installing python3, rsync, sudo"
    run_as_root 'set -e
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq
        apt-get install -y -qq python3 rsync sudo'
}

create_bot_user() {
    echo "==> Creating user $BOT_USER (group sudo)"
    run_as_root 'set -e
        id "$1" >/dev/null 2>&1 || useradd --create-home --shell /bin/bash "$1"
        usermod --append --groups sudo "$1"' "$BOT_USER"
}

# sudo asks for the user's own password, so without one sudo is unusable.
set_bot_user_password_if_missing() {
    if [[ $(run_as_root 'passwd --status "$1" | cut -d" " -f2' "$BOT_USER") == P ]]; then
        return
    fi
    if [[ ! -t 0 ]]; then
        echo "==> WARNING: no terminal, so no password set; run 'passwd $BOT_USER' on the server for sudo"
        return
    fi
    echo "==> Set a password for $BOT_USER (needed for sudo)"
    ssh -t "${SSH_OPTIONS[@]}" "$REMOTE" passwd "$BOT_USER"
}

authorize_ssh_key() {
    local public_key_file=$1
    echo "==> Authorizing $public_key_file for $BOT_USER"
    run_as_root 'set -e
        home=$(getent passwd "$1" | cut -d: -f6)
        install -d -m 700 -o "$1" -g "$1" "$home/.ssh"
        keys=$home/.ssh/authorized_keys
        touch "$keys"
        grep -qxF "$2" "$keys" || echo "$2" >> "$keys"
        chown "$1:$1" "$keys"
        chmod 600 "$keys"' "$BOT_USER" "$(cat "$public_key_file")"
}

copy_bot() {
    echo "==> Copying bot to $BOT_DIR"
    local excludes=()
    local pattern
    for pattern in "${NOT_DEPLOYED[@]}" "${SERVER_STATE_FILES[@]}"; do
        excludes+=(--exclude "$pattern")
    done
    sync_to_bot_dir --delete "${excludes[@]}" "$PROJECT_DIR/"
    sync_to_bot_dir --ignore-existing "${SERVER_STATE_FILES[@]/#/$PROJECT_DIR/}"
    # bot.conf holds the NickServ password.
    run_as_root 'chmod 600 "$1/bot.conf"' "$BOT_DIR"
}

sync_to_bot_dir() {
    rsync -a --chown="$BOT_USER:$BOT_USER" -e "ssh ${SSH_OPTIONS[*]}" "$@" "$REMOTE:$BOT_DIR/"
}

install_service() {
    echo "==> Installing and (re)starting $SERVICE_NAME.service"
    rsync -a --chown=root:root -e "ssh ${SSH_OPTIONS[*]}" \
        "$PROJECT_DIR/deploy/$SERVICE_NAME.service" "$REMOTE:/etc/systemd/system/"
    run_as_root 'set -e
        systemctl daemon-reload
        systemctl enable "$1"
        systemctl restart "$1"' "$SERVICE_NAME"
}

show_service_status() {
    sleep 3  # give the bot a moment to log its connection attempt
    run_as_root 'systemctl --no-pager status "$1"; journalctl --no-pager -u "$1" -n 15' "$SERVICE_NAME"
}

main "$@"
