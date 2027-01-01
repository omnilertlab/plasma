{
  description = "Plasma — ~1MB container TUI + safe MCP server (Docker/Podman)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      version = "0.3.0";
      # Release binaries, verified against the release SHA256SUMS.
      # (Building from source needs the Blood toolchain + package
      # fetches, which don't fit the Nix sandbox; the Dockerfile is
      # the from-source route.)
      assets = {
        x86_64-linux = {
          asset = "plasma-linux-x86_64";
          sha256 = "8674e8445ed2e4519fdc8a5188618debca2cbe103c7b26cf3dc54bb3383b61a6";
        };
        aarch64-linux = {
          asset = "plasma-linux-arm64";
          sha256 = "369bfd220cf62ce558718f6be8cd283392e8f6d7059f0f986d4f1e4790fc2548";
        };
        aarch64-darwin = {
          asset = "plasma-macos-arm64";
          sha256 = "27040ffd6d473d29cd417f44287609835037a5af57ea93196bd754486bb0e34c";
        };
        x86_64-darwin = {
          asset = "plasma-macos-x86_64";
          sha256 = "a86e42fc2152b690a8ae45cf85bba04971bcb073b620f45f8ebf08cda23e183e";
        };
      };
      forSystems = nixpkgs.lib.genAttrs (builtins.attrNames assets);
    in
    {
      packages = forSystems (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          inherit (assets.${system}) asset sha256;
        in
        {
          default = pkgs.stdenvNoCC.mkDerivation {
            pname = "plasma";
            inherit version;
            src = pkgs.fetchurl {
              url = "https://github.com/omnilertlab/plasma/releases/download/v${version}/${asset}";
              inherit sha256;
            };
            dontUnpack = true;
            installPhase = ''
              install -Dm755 $src $out/bin/plasma
            '';
            meta = with pkgs.lib; {
              description = "~1MB container TUI + safe MCP server: disk reclaim, OOM diagnostics, port maps";
              homepage = "https://omnilertlab.github.io/plasma/";
              license = licenses.mit;
              platforms = builtins.attrNames assets;
              mainProgram = "plasma";
            };
          };
        });

      apps = forSystems (system: {
        default = {
          type = "app";
          program = "${self.packages.${system}.default}/bin/plasma";
        };
      });
    };
}
