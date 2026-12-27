# Upload and pull request

Not executed. Run these commands yourself, on a machine that holds your GitHub
credentials and GPG key, so authorship and signing are yours.

## 1. Configure your identity and signing key (once)

```bash
git config user.name "Noah Chou"
git config user.email "1966322816@qq.com"
git config user.signingkey "<YOUR_GPG_KEY_ID>"
git config commit.gpgsign true
```

## 2. Sign the four prepared commits

The commits were created locally without a signature (no private key was
available here). Re-sign them, keeping messages and content identical:

```bash
git checkout feat/plugin-upgrade
git rebase --exec 'git commit --amend --no-edit -S' 78e9a6e
git log --show-signature -4
```

## 3. Push and open the pull request

```bash
git push -u origin feat/plugin-upgrade
```

```bash
gh pr create \
  --base master \
  --head feat/plugin-upgrade \
  --title "Add plugin system with SphinxGo and yieldpoint integrations" \
  --body-file REPORT.md
```

Do not publish to PyPI or npm, and do not tag a release.
