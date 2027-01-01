{
  description = "Plasma — ~1MB container TUI + safe MCP server (Docker/Podman)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      version = "0.5.0";
      # Release binaries, verified against the release SHA256SUMS.
      # (Building from source needs the Blood toolchain + package
      # fetches, which don't fit the Nix sandbox; the Dockerfile is
      # the from-source route.)
      assets = {
        x86_64-linux = {
          asset = "plasma-linux-x86_64";
          sha256 = "3cfd3db3d5ca62f1544945cd76e8a85af79c601143501245880b408d34f48666";
        };
        aarch64-linux = {
          asset = "plasma-linux-arm64";
          sha256 = "b1900526cb08353ea772da246425d0583bb3986a8694fb07f0104646e902bec8";
        };
        aarch64-darwin = {
          asset = "plasma-macos-arm64";
          sha256 = "cf7f411790ec0052fbf1e5af3097bec5a7f68a6a747f1e5bc69226c2444cf51e";
        };
        x86_64-darwin = {
          asset = "plasma-macos-x86_64";
          sha256 = "30817a4b2a21cb42687c982887cdbc6aa59016c5700739574e6739f9d79edd3c";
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
