{
  description = "Plasma — sub-1MB container TUI + safe MCP server (Docker/Podman)";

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
          sha256 = "0000000000000000000000000000000000000000000000000000000000000000";
        };
        aarch64-linux = {
          asset = "plasma-linux-arm64";
          sha256 = "0000000000000000000000000000000000000000000000000000000000000000";
        };
        aarch64-darwin = {
          asset = "plasma-macos-arm64";
          sha256 = "0000000000000000000000000000000000000000000000000000000000000000";
        };
        x86_64-darwin = {
          asset = "plasma-macos-x86_64";
          sha256 = "0000000000000000000000000000000000000000000000000000000000000000";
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
              description = "Sub-1MB container TUI + safe MCP server: disk reclaim, OOM diagnostics, port maps";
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
