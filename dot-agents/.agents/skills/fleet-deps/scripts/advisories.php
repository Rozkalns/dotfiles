<?php
// READ-ONLY. Lists security advisories, published in the packages' own GitHub repos, that the
// locked versions lack, and newer releases whose notes mention security. Usage: php advisories.php <clone> [git ref, default origin/main]
// Reads the lockfiles from git, so a stale clone cannot hide anything. Covers every locked
// package, direct or not. Answers are cached for an hour per GitHub repo.
[$dir, $ref] = [$argv[1], $argv[2] ?? 'origin/main'];
$show = fn (string $f) => json_decode((string) shell_exec('git -C '.escapeshellarg($dir).' show '.escapeshellarg("$ref:$f").' 2>/dev/null'), true);
$slug = fn (?string $u) => preg_match('#github(?:\.com[/:]|:)([\w.-]+/[\w.-]+?)(?:\.git)?(?:[/\#].*)?$#', (string) $u, $m) ? $m[1] : null;
$packages = []; $noRepo = 0;
$lock = $show('composer.lock');
foreach ([...($lock['packages'] ?? []), ...($lock['packages-dev'] ?? [])] as $p) {
    $s = $slug($p['source']['url'] ?? null);
    if ($s === null) { $noRepo++; continue; }
    $packages[] = [$p['name'], ltrim($p['version'], 'v'), preg_replace('#^symfony/.*#', 'symfony/symfony', $s)];
}
foreach (($show('package-lock.json')['packages'] ?? []) as $path => $p) {
    if ($path === '' || ! isset($p['version'])) continue;
    $name = preg_replace('#.*node_modules/#', '', $path);
    $meta = json_decode((string) @file_get_contents("$dir/$path/package.json"), true)['repository'] ?? null;
    $url = is_array($meta) ? ($meta['url'] ?? null) : $meta;
    $s = $slug($url) ?? (is_string($url) && preg_match('#^[\w.-]+/[\w.-]+$#', $url) ? $url : null);
    if ($s === null) { $noRepo++; continue; }
    $packages[] = [$name, $p['version'], $s];
}
if ($packages === []) { echo "!! no lockfile could be read at $ref\n"; exit; }
$cache = sys_get_temp_dir().'/fleet-advisories'; @mkdir($cache);
$file = fn ($s) => $cache.'/'.strtr($s, '/', '~').'.json';
$failed = [];
$fetch = function (array $slugs, string $kind, string $query) use ($cache, &$failed): void {
$file = fn ($s) => $cache.'/'.strtr($s, '/', '~').$kind;
$need = array_filter(array_unique($slugs), fn ($s) => ! is_file($file($s)) || filemtime($file($s)) < time() - 3600);
foreach (array_chunk(array_values($need), 8) as $batch) {
    $run = [];
    foreach ($batch as $s) $run[$s] = proc_open(['gh', 'api', "repos/$s/$query"], [1 => ['file', $file($s).'.tmp', 'w'], 2 => ['file', $file($s).'.err', 'w']], $x);
    foreach ($run as $s => $h) {
        $code = proc_close($h);
        $missing = $code !== 0 && str_contains((string) file_get_contents($file($s).'.err'), 'HTTP 404');
        if ($code === 0) rename($file($s).'.tmp', $file($s));
        elseif ($missing) file_put_contents($file($s), '[]');
        else $failed[] = $s;
    }
}
};
$fetch(array_column($packages, 2), '.json', 'security-advisories?state=published&per_page=100');
$fetch(array_column($packages, 2), '.rel.json', 'releases?per_page=50');
// true = version is inside the range; null = range not understood
function inRange(string $v, string $range): ?bool {
    $known = false;
    foreach (explode('||', $range) as $part) {
        preg_match_all('/(<=|>=|<|>|=)?\s*v?(\d+(?:\.\d+)+[\w.+-]*)\s*(<=|<(?!\s*v?\d))?/', $part, $m, PREG_SET_ORDER);
        if (! $m) continue;
        $known = true; $ok = true;
        foreach ($m as $c) $ok = $ok && version_compare($v, $c[2], ($c[1] ?: ($c[3] ?? '')) ?: '=');
        if ($ok) return true;
    }
    return $known ? false : null;
}
$out = [];
foreach ($packages as [$name, $v, $s]) {
    foreach (json_decode((string) @file_get_contents($file($s)), true) ?: [] as $a) {
        foreach ($a['vulnerabilities'] ?? [] as $w) {
            if (($w['package']['name'] ?? null) !== $name) continue;
            if (inRange($v, $w['vulnerable_version_range'] ?? '') === false) continue;
            preg_match_all('/\d+(?:\.\d+)+/', $w['patched_versions'] ?? '', $f);
            $vp = explode('.', $v);
            $same = array_filter($f[0], fn ($x) => explode('.', $x)[0] === $vp[0]);
            $minor = array_filter($same, fn ($x) => explode('.', $x)[1] === $vp[1]);
            // No fix on our major: an entry for an older line. Our line has its own entry.
            $fixed = array_filter($minor ?: $same ?: $f[0], fn ($x) => version_compare($v, $x, '>='));
            if ($fixed) continue;
            $out["$name $v\t".($f[0] ? 'fixed in '.implode(', ', array_unique($f[0])) : 'NO FIX YET')."\t{$a['severity']}\t{$a['ghsa_id']}\t".substr($a['published_at'], 0, 10)."\t{$a['summary']}"] = 1;
        }
    }
}
ksort($out);
echo $out ? implode("\n", array_keys($out))."\n" : "(none)\n";
echo 'checked '.count($packages)." locked packages at $ref; $noRepo without a GitHub repo were not checked\n";
$notes = [];
// Symfony's notes cover the whole monorepo, so they say nothing about one package; its advisories are read above.
foreach ($packages as [$name, $v, $s]) {
    if ($s === 'symfony/symfony') continue;
    foreach (json_decode((string) @file_get_contents($cache.'/'.strtr($s, '/', '~').'.rel.json'), true) ?: [] as $r) {
        if ($r['prerelease'] || ! preg_match('#^(?:'.preg_quote($name, '#').'@)?v?(\d+(?:\.\d+)+)$#', $r['tag_name'], $m)) continue;
        if (explode('.', $m[1])[0] !== explode('.', $v)[0] || version_compare($m[1], $v, '<=')) continue;
        if (preg_match('/^.*(?:\bsecurity\b|\bvulnerabilit|\badvisor(?:y|ies)\b|CVE-\d|GHSA-).*$/mi', (string) $r['body'], $l)) {
            $notes["$name $v\t{$m[1]}\t".substr($r['published_at'], 0, 10)."\t".mb_substr(trim($l[0]), 0, 140)] = 1;
        }
    }
}
ksort($notes);
echo "newer releases whose notes mention security:\n".($notes ? implode("\n", array_keys($notes))."\n" : "(none)\n");
$failed = array_values(array_unique($failed));
echo 'VERDICT: '.($out || $notes ? 'ACTION ('.count($out).' advisories, '.count($notes).' release notes)' : ($failed ? 'INCOMPLETE' : 'CLEAN'))."\n";
if ($failed) echo '!! '.count($failed).' repo(s) could not be read, so they are NOT checked: '.implode(', ', array_slice($failed, 0, 10))."\n";
