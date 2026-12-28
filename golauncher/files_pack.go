package main

import (
	"regexp"
	"strings"
)

var safePackAssetName = regexp.MustCompile(`^[A-Za-z0-9_.-]+$`)

func maxManifestFiles() int {
	if netCfg.MaxManifestFiles > 0 {
		return netCfg.MaxManifestFiles
	}
	return 96
}

// validPackAssetPath allows strictly flat Resource/*.brf and Textures/*.dds entries
// listed in build-manifest.json while blocking path traversal and executable suffixes.
func validPackAssetPath(name string) bool {
	var base, suffix string
	switch {
	case strings.HasPrefix(name, "Resource/"):
		base = strings.TrimPrefix(name, "Resource/")
		suffix = ".brf"
	case strings.HasPrefix(name, "Textures/"):
		base = strings.TrimPrefix(name, "Textures/")
		suffix = ".dds"
	default:
		return false
	}
	if strings.Contains(base, "/") || strings.Contains(base, "\\") || strings.Contains(base, "..") {
		return false
	}
	return safePackAssetName.MatchString(base) && strings.HasSuffix(strings.ToLower(base), suffix)
}
