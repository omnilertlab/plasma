{
  description = "Plasma — ~1MB container TUI + safe MCP server (Docker/Podman)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      version = "0.4.0";
      # Release binaries, verified against the release SHA256SUMS.
      # (Building from source needs the Blood toolchain + package
      # fetches, which don't fit the Nix sandbox; the Dockerfile is
      # the from-source route.)
      assets = {
        x86_64-linux = {
          asset = "plasma-linux-x86_64";
          sha256 = "120fcc938f528f8e568003e8c24cadbbcb553a73a8be5bde91318b3c0318800e";
        };
        aarch64-linux = {
          asset = "plasma-linux-arm64";
          sha256 = "72704fce998bd76b3b7892e9c9059dd4490bd9de88c00a8ede31b945c2cb2fe7";
        };
        aarch64-darwin = {
          asset = "plasma-macos-arm64";
          sha256 = "445c7dcc0dbada07c9b3ad0b679c889c2a1b4c575f62b190e3b8bd1c4e53303e";
        };
        x86_64-darwin = {
          asset = "plasma-macos-x86_64";
          sha256 = "a4c7c4b24b415a79b07bbbc3b98d8c76cc57bc05d72d6c031186d925c599f56b";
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
