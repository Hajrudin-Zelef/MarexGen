package navigateur

import "os/exec"

func execLookPathPlateforme(nom string) (string, error) {
	return exec.LookPath(nom)
}
