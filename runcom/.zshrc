# zsh Options
setopt HIST_IGNORE_ALL_DUPS

# Load all modular config files safely
# Files are loaded in alphanumeric order (00-*, 05-*, etc.)
for f in ~/.zsh.d/*.zsh; do
  [ -f "$f" ] && source "$f"
done

# Local machine-specific config (gitignored - for Herd, work-specific stuff, etc.)
[ -f "$HOME/.zshrc.local" ] && source "$HOME/.zshrc.local"


# Herd injected PHP 8.4 configuration.
export HERD_PHP_84_INI_SCAN_DIR="/Users/roberts/Library/Application Support/Herd/config/php/84/"


# Herd injected PHP 8.5 configuration.
export HERD_PHP_85_INI_SCAN_DIR="/Users/roberts/Library/Application Support/Herd/config/php/85/"


# Herd injected PHP 8.2 configuration.
export HERD_PHP_82_INI_SCAN_DIR="/Users/roberts/Library/Application Support/Herd/config/php/82/"

# Added by LM Studio CLI (lms)
export PATH="$PATH:/Users/roberts/.lmstudio/bin"
# End of LM Studio CLI section



# Herd injected PHP binary.
export PATH="/Users/roberts/Library/Application Support/Herd/bin":$PATH


# Herd injected NVM configuration
export NVM_DIR="/Users/roberts/Library/Application Support/Herd/config/nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"  # This loads nvm

[[ -f "/Applications/Herd.app/Contents/Resources/config/shell/zshrc.zsh" ]] && builtin source "/Applications/Herd.app/Contents/Resources/config/shell/zshrc.zsh"