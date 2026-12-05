#!/usr/bin/env bash
set -euo pipefail

action=$1
destination=$2
target_prefix=$3
catalog=content/skills

skills=()
for entry in "$catalog"/*; do
    [[ -d "$entry" && "$entry" != "$catalog/node_modules" ]] || continue
    if [[ -f "$entry/SKILL.md" ]]; then
        skills+=("$entry")
    elif [[ ! -L "$entry" ]]; then
        for skill in "$entry"/*; do
            [[ -d "$skill" && -f "$skill/SKILL.md" ]] && skills+=("$skill")
        done
    fi
done

legacy_project_link=false
if [[ -L "$destination" ]]; then
    if [[ "$destination" == .claude/skills && "$(readlink "$destination")" == ../content/skills ]]; then
        legacy_project_link=true
    else
        printf '%s is a symlink. Move it aside before installing skills.\n' "$destination" >&2
        exit 1
    fi
elif [[ -e "$destination" && ! -d "$destination" ]]; then
    printf '%s is not a directory.\n' "$destination" >&2
    exit 1
fi

managed_link() {
    local link=$1 expected=$2 legacy=$3 actual
    [[ -L "$link" ]] || return 1
    actual=$(readlink "$link")
    [[ "$actual" == "$expected" || "$actual" == "$legacy" ]]
}

if [[ "$action" == uninstall ]]; then
    for skill in "${skills[@]}"; do
        name="${skill##*/}"
        link="$destination/$name"
        if managed_link "$link" "$target_prefix/${skill#"$catalog"/}" "$target_prefix/$name"; then
            unlink "$link"
        fi
    done
    exit 0
fi

seen='|'
for skill in "${skills[@]}"; do
    name="${skill##*/}"
    link="$destination/$name"
    if [[ "$seen" == *"|$name|"* ]]; then
        printf 'More than one catalog skill is named %s.\n' "$name" >&2
        exit 1
    fi
    seen+="$name|"
    if [[ "$legacy_project_link" == false && ( -e "$link" || -L "$link" ) ]] &&
        ! managed_link "$link" "$target_prefix/${skill#"$catalog"/}" "$target_prefix/$name"; then
        printf '%s already exists. Move it aside before installing skills.\n' "$link" >&2
        exit 1
    fi
done

[[ "$action" == install ]] || exit 0
if [[ "$legacy_project_link" == true ]]; then
    unlink "$destination"
fi
mkdir -p "$destination"
for skill in "${skills[@]}"; do
    name="${skill##*/}"
    link="$destination/$name"
    target="$target_prefix/${skill#"$catalog"/}"
    if [[ -L "$link" ]]; then
        [[ "$(readlink "$link")" == "$target" ]] && continue
        if ! managed_link "$link" "$target" "$target_prefix/$name"; then
            printf '%s changed during installation.\n' "$link" >&2
            exit 1
        fi
        unlink "$link"
    fi
    ln -sn "$target" "$link"
done
