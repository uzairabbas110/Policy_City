
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, useGLTF, Html } from "@react-three/drei";
import * as THREE from "three";
import "./App.css";
import {
  fetchHealth,
  fetchCitizens,
  fetchCitizenProfile,
  applyBusFarePolicy,
  applyCustomPolicy,
  fetchSimulationResults,
  resetSimulation,
  chatWithCitizen,
  runSelfImprovement,
  runCspExperiment,
  fetchExperimentComparison
} from "./api/api";

import {
  LayoutDashboard,
  Building2,
  Users,
  SlidersHorizontal,
  ChartNoAxesCombined,
  Bus,
  Leaf,
  GraduationCap,
  ShieldCheck,
  UserRound,
  RotateCcw,
  Play,
  MapPin,
  Activity,
  CloudSun,
  CarFront,
  X,
  Plus,
  CheckCircle2,
  Wallet,
  TrendingUp,
  Send,
  Sparkles,
  FlaskConical,
  AlertTriangle,
  Search
} from "lucide-react";

import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  ScatterChart,
  Scatter,
  ZAxis,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend
} from "recharts";

/* =====================================================
   CITY DATA
===================================================== */

const cityBuildings = [
  [-48, -25, 10, 12, 24, "#aab4bd", "#243b4e", 0],
  [-33, -25, 11, 12, 34, "#c0c1bd", "#263e51", 1],
  [-17, -25, 10, 12, 19, "#9da9b0", "#344a5b", 2],
  [17, -25, 12, 12, 29, "#b5b8b5", "#253e51", 1],
  [34, -25, 11, 12, 39, "#a6b3bd", "#20384b", 0],
  [49, -25, 10, 12, 22, "#c1bcb2", "#3b4b58", 2],

  [-48, 25, 11, 12, 30, "#b7b8b2", "#253e51", 1],
  [-33, 25, 10, 12, 21, "#a5b1b8", "#30485b", 0],
  [-17, 25, 12, 12, 37, "#c1c5c4", "#233b4e", 2],
  [17, 25, 10, 12, 22, "#aab4ba", "#293f51", 0],
  [34, 25, 12, 12, 35, "#b5b9b7", "#263e50", 1],
  [49, 25, 10, 12, 26, "#b7b2a9", "#33495a", 2],

  [-48, -43, 12, 11, 16, "#b8b9b3", "#3b4e5d", 2],
  [-30, -43, 13, 11, 21, "#aeb9bf", "#263e51", 1],
  [-12, -43, 12, 11, 14, "#c1bcb4", "#354a59", 0],
  [12, -43, 12, 11, 19, "#b2b7b5", "#2d4657", 1],
  [30, -43, 13, 11, 24, "#a7b3bb", "#243d50", 2],
  [48, -43, 12, 11, 17, "#c0beb5", "#354958", 0],

  [-48, 43, 12, 11, 20, "#b5b8b5", "#2b4355", 1],
  [-30, 43, 12, 11, 16, "#c1bcb3", "#344b5b", 2],
  [-12, 43, 12, 11, 25, "#a8b5bd", "#263e51", 0],
  [12, 43, 12, 11, 17, "#c0c1bc", "#304858", 1],
  [30, 43, 12, 11, 22, "#adb8bd", "#273f52", 2],
  [48, 43, 12, 11, 18, "#bcbab2", "#35495a", 0]
];

const vehicleData = [
  { type: "car", startX: -48, lane: -3, speed: 5, height: 1.35 },
  { type: "car", startX: -12, lane: -3, speed: 4, height: 1.35 },
  { type: "car", startX: 42, lane: 3, speed: -4.5, height: 1.35 },
  { type: "car", startX: 8, lane: 3, speed: -3.5, height: 1.35 },
  { type: "bus", startX: -55, lane: 5.5, speed: 3, height: 2.4 }
];

/* =====================================================
   3D VEHICLES
===================================================== */

function TrafficVehicle({ url, startX, lane, speed, height }) {
  const vehicleRef = useRef();
  const { scene } = useGLTF(url);

  const vehicle = useMemo(() => {
    const clone = scene.clone(true);
    clone.updateMatrixWorld(true);

    const box = new THREE.Box3().setFromObject(clone);
    const size = new THREE.Vector3();
    const center = new THREE.Vector3();

    box.getSize(size);
    box.getCenter(center);

    const scale = height / Math.max(size.y, 0.001);

    clone.scale.setScalar(scale);
    clone.position.set(
      -center.x * scale,
      -box.min.y * scale,
      -center.z * scale
    );

    clone.traverse((child) => {
      if (child.isMesh) {
        child.castShadow = false;
        child.receiveShadow = false;
      }
    });

    return clone;
  }, [scene, height]);

  useFrame((_, delta) => {
    if (!vehicleRef.current) return;

    vehicleRef.current.position.x += speed * delta;

    if (vehicleRef.current.position.x > 65) {
      vehicleRef.current.position.x = -65;
    }

    if (vehicleRef.current.position.x < -65) {
      vehicleRef.current.position.x = 65;
    }

    vehicleRef.current.rotation.y =
      Math.PI / 2 + (speed < 0 ? Math.PI : 0);
  });

  return (
    <group ref={vehicleRef} position={[startX, 0.08, lane]}>
      <primitive object={vehicle} />
    </group>
  );
}

useGLTF.preload("/models/bus.glb");
useGLTF.preload("/models/car.glb");

/* =====================================================
   BUILDINGS (PROCEDURAL WINDOW TEXTURES — 1 DRAW CALL)
===================================================== */

const _facadeTextureCache = new Map();

function getFacadeTexture(color, glass, columns, rows) {
  const key = `${color}|${glass}|${columns}|${rows}`;
  if (_facadeTextureCache.has(key)) {
    return _facadeTextureCache.get(key);
  }
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = color;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  const padX = canvas.width / columns;
  const padY = (canvas.height * 0.88) / rows;
  const winW = padX * 0.62;
  const winH = padY * 0.56;

  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < columns; c++) {
      const x = c * padX + (padX - winW) * 0.5;
      const y = canvas.height * 0.06 + r * padY + (padY - winH) * 0.5;
      // Subtle warm-lit window accents for crisp realism
      ctx.fillStyle = (r * 7 + c * 3) % 11 === 0 ? "#9ec5e6" : glass;
      ctx.fillRect(x, y, winW, winH);
    }
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  _facadeTextureCache.set(key, texture);
  return texture;
}

function CityBuilding({
  position,
  width = 10,
  depth = 10,
  height = 20,
  color = "#aeb9c5",
  glass = "#263d50",
  style = 0
}) {
  const materials = useMemo(() => {
    const cols = Math.max(3, Math.floor(width / 1.8));
    const rows = Math.max(4, Math.floor(height / 2.4));
    const facadeTex = getFacadeTexture(color, glass, cols, rows);
    const sideMat = new THREE.MeshStandardMaterial({
      map: facadeTex,
      roughness: style === 1 ? 0.35 : 0.65,
      metalness: style === 1 ? 0.35 : 0.12
    });
    const roofMat = new THREE.MeshStandardMaterial({
      color: "#6b7780",
      roughness: 0.8
    });
    // Box face order: +x, -x, +y (roof), -y (bottom), +z, -z
    return [sideMat, sideMat, roofMat, roofMat, sideMat, sideMat];
  }, [color, glass, width, height, style]);

  return (
    <group position={position}>
      <mesh position={[0, height / 2, 0]} material={materials} castShadow receiveShadow>
        <boxGeometry args={[width, height, depth]} />
      </mesh>

      <mesh position={[0, 1, 0]}>
        <boxGeometry args={[width + 0.3, 2, depth + 0.3]} />
        <meshStandardMaterial color="#68747c" />
      </mesh>

      <mesh position={[0, height + 0.35, 0]}>
        <boxGeometry args={[width * 0.55, 0.7, depth * 0.55]} />
        <meshStandardMaterial color="#626e77" />
      </mesh>
    </group>
  );
}

/* =====================================================
   TREES AND GREEN SPACES (SHARED LOW-POLY GEOMETRIES)
===================================================== */

const TREE_TRUNK_GEO = new THREE.CylinderGeometry(0.16, 0.27, 3.6, 7);
const TREE_CANOPY_MAIN_GEO = new THREE.IcosahedronGeometry(1.55, 1);
const TREE_CANOPY_SUB_GEO = new THREE.IcosahedronGeometry(1.05, 0);
const TREE_TRUNK_MAT = new THREE.MeshStandardMaterial({ color: "#57402e", roughness: 0.95 });
const TREE_LEAF_MAIN_MAT = new THREE.MeshStandardMaterial({ color: "#345a40", roughness: 1 });
const TREE_LEAF_SUB_MAT = new THREE.MeshStandardMaterial({ color: "#416b49", roughness: 1 });

function RealisticTree({ position, scale = 1 }) {
  return (
    <group position={position} scale={scale}>
      <mesh position={[0, 1.8, 0]} geometry={TREE_TRUNK_GEO} material={TREE_TRUNK_MAT} />
      <mesh position={[0, 4, 0]} geometry={TREE_CANOPY_MAIN_GEO} material={TREE_LEAF_MAIN_MAT} />
      <mesh position={[0.6, 4.3, 0.2]} geometry={TREE_CANOPY_SUB_GEO} material={TREE_LEAF_SUB_MAT} />
    </group>
  );
}

function GreenSpace({ position, width = 12, depth = 9 }) {
  return (
    <group position={position}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.04, 0]}>
        <planeGeometry args={[width, depth]} />
        <meshStandardMaterial color="#526c50" roughness={1} />
      </mesh>
    </group>
  );
}

/* =====================================================
   ROADS
===================================================== */

function CityRoads() {
  return (
    <group>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.18, 0]}>
        <planeGeometry args={[145, 115]} />
        <meshStandardMaterial color="#858e87" />
      </mesh>

      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[145, 15]} />
        <meshStandardMaterial color="#292e34" />
      </mesh>

      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.015, 0]}>
        <planeGeometry args={[15, 115]} />
        <meshStandardMaterial color="#292e34" />
      </mesh>

      {[-4.8, 4.8].map((z) => (
        <mesh key={`hz-${z}`} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.035, z]}>
          <planeGeometry args={[145, 0.16]} />
          <meshStandardMaterial color="#e9e5d7" />
        </mesh>
      ))}

      {[-4.8, 4.8].map((x) => (
        <mesh key={`vx-${x}`} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.04, 0]}>
          <planeGeometry args={[0.16, 115]} />
          <meshStandardMaterial color="#e9e5d7" />
        </mesh>
      ))}

      {Array.from({ length: 25 }).map((_, i) => (
        <mesh
          key={`dash-${i}`}
          rotation={[-Math.PI / 2, 0, 0]}
          position={[-70 + i * 5.8, 0.045, 0]}
        >
          <planeGeometry args={[2.7, 0.16]} />
          <meshStandardMaterial color="#f5f0df" />
        </mesh>
      ))}

      {[-9.3, 9.3].map((z) => (
        <mesh key={`sz-${z}`} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.04, z]}>
          <planeGeometry args={[145, 3.5]} />
          <meshStandardMaterial color="#b8b8b1" />
        </mesh>
      ))}

      {[-9.3, 9.3].map((x) => (
        <mesh key={`sx-${x}`} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.05, 0]}>
          <planeGeometry args={[3.5, 115]} />
          <meshStandardMaterial color="#b8b8b1" />
        </mesh>
      ))}

      {Array.from({ length: 9 }).map((_, i) => (
        <mesh
          key={`cross-${i}`}
          rotation={[-Math.PI / 2, 0, 0]}
          position={[-5.5 + i * 1.35, 0.06, -8.1]}
        >
          <planeGeometry args={[0.75, 2.1]} />
          <meshStandardMaterial color="#f1f1eb" />
        </mesh>
      ))}

      <mesh position={[0, 0.16, 0]}>
        <boxGeometry args={[145, 0.28, 0.65]} />
        <meshStandardMaterial color="#a6a79d" />
      </mesh>

      {Array.from({ length: 28 }).map((_, i) => (
        <mesh key={`plant-${i}`} position={[-69 + i * 5.1, 0.5, 0]}>
          <sphereGeometry args={[0.35, 10, 8]} />
          <meshStandardMaterial color="#416b45" />
        </mesh>
      ))}
    </group>
  );
}

/* =====================================================
   STREETLIGHTS AND TRAFFIC SIGNALS
===================================================== */

function CityStreetlight({ position }) {
  return (
    <group position={position}>
      <mesh position={[0, 3, 0]}>
        <cylinderGeometry args={[0.09, 0.13, 6, 12]} />
        <meshStandardMaterial color="#424a50" metalness={0.7} />
      </mesh>

      <mesh position={[0.85, 5.85, 0]}>
        <boxGeometry args={[1.8, 0.12, 0.16]} />
        <meshStandardMaterial color="#424a50" />
      </mesh>

      <mesh position={[1.6, 5.7, 0]}>
        <boxGeometry args={[0.75, 0.18, 0.38]} />
        <meshStandardMaterial
          color="#f7e7bb"
          emissive="#ffe5a6"
          emissiveIntensity={1.2}
        />
      </mesh>
    </group>
  );
}

function TrafficSignal({ position }) {
  return (
    <group position={position}>
      <mesh position={[0, 2.1, 0]}>
        <cylinderGeometry args={[0.08, 0.1, 4.2, 10]} />
        <meshStandardMaterial color="#30383e" />
      </mesh>

      <mesh position={[0, 4.1, 0]}>
        <boxGeometry args={[0.55, 1.3, 0.38]} />
        <meshStandardMaterial color="#171d21" />
      </mesh>

      {[
        { y: 4.48, color: "#e84a42" },
        { y: 4.1, color: "#f2c34d" },
        { y: 3.72, color: "#45a66b" }
      ].map((light) => (
        <mesh key={light.color} position={[0, light.y, 0.21]}>
          <circleGeometry args={[0.13, 20]} />
          <meshStandardMaterial
            color={light.color}
            emissive={light.color}
            emissiveIntensity={0.7}
          />
        </mesh>
      ))}
    </group>
  );
}

/* =====================================================
   PARKING AND BENCHES
===================================================== */

function ParkingArea({ position }) {
  return (
    <group position={position}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, 0]}>
        <planeGeometry args={[13, 9]} />
        <meshStandardMaterial color="#555c60" />
      </mesh>

      {Array.from({ length: 6 }).map((_, i) => (
        <mesh
          key={i}
          rotation={[-Math.PI / 2, 0, 0]}
          position={[-5.4 + i * 2.15, 0.06, 0]}
        >
          <planeGeometry args={[0.09, 8]} />
          <meshStandardMaterial color="#e5e4dc" />
        </mesh>
      ))}
    </group>
  );
}

function CityBench({ position }) {
  return (
    <group position={position}>
      <mesh position={[0, 0.65, 0]}>
        <boxGeometry args={[1.8, 0.16, 0.55]} />
        <meshStandardMaterial color="#72523d" />
      </mesh>

      <mesh position={[0, 0.95, -0.2]}>
        <boxGeometry args={[1.8, 0.65, 0.12]} />
        <meshStandardMaterial color="#72523d" />
      </mesh>

      {[-0.65, 0.65].map((x) => (
        <mesh key={x} position={[x, 0.3, 0]}>
          <boxGeometry args={[0.12, 0.65, 0.12]} />
          <meshStandardMaterial color="#333b40" />
        </mesh>
      ))}
    </group>
  );
}

/* =====================================================
   3D LANDMARKS: BUS STOPS, SCHOOL, SHOPS & RICKSHAWS
===================================================== */

const MODE_COLORS = {
  Bus: "#3b82f6",
  Walking: "#22c55e",
  Rickshaw: "#f59e0b",
  RideShare: "#a855f7",
  Carpool: "#a855f7",
  Car: "#64748b"
};

function BusStop3D({ position, rotationY = 0, label = "BUS STOP", mood = "neutral" }) {
  const roofColor =
    mood === "angry" ? "#dc2626" : mood === "happy" ? "#16a34a" : "#2563eb";
  const signColor =
    mood === "angry" ? "#ef4444" : mood === "happy" ? "#22c55e" : "#2563eb";
  const badgeClass =
    mood === "angry" ? "landmark-alert" : mood === "happy" ? "landmark-happy" : "";
  const displayLabel =
    mood === "happy" ? `${label} · FARE CUT` : mood === "angry" ? `${label} · HIKE ALERT` : label;

  return (
    <group position={position} rotation={[0, rotationY, 0]}>
      {/* Concrete pad */}
      <mesh position={[0, 0.08, 0]} receiveShadow>
        <boxGeometry args={[6.5, 0.16, 2.4]} />
        <meshStandardMaterial color="#cfd4d9" />
      </mesh>
      {/* Back glass wall */}
      <mesh position={[0, 1.5, -0.95]}>
        <boxGeometry args={[5.4, 2.6, 0.12]} />
        <meshStandardMaterial color="#93c5fd" transparent opacity={0.45} metalness={0.3} roughness={0.15} />
      </mesh>
      {/* Support pillars */}
      {[-2.6, 2.6].map((x) => (
        <mesh key={x} position={[x, 1.45, -0.9]}>
          <cylinderGeometry args={[0.1, 0.1, 2.8, 10]} />
          <meshStandardMaterial color="#1e3a5f" metalness={0.6} />
        </mesh>
      ))}
      {/* Shelter roof */}
      <mesh position={[0, 2.9, -0.1]}>
        <boxGeometry args={[6.2, 0.18, 2.3]} />
        <meshStandardMaterial color={roofColor} roughness={0.35} />
      </mesh>
      {/* Waiting bench */}
      <mesh position={[0, 0.58, -0.45]}>
        <boxGeometry args={[3.6, 0.14, 0.55]} />
        <meshStandardMaterial color="#7c5338" />
      </mesh>
      {/* Bus stop pole & sign */}
      <mesh position={[3.3, 1.9, 0.7]}>
        <cylinderGeometry args={[0.07, 0.07, 3.8, 8]} />
        <meshStandardMaterial color="#334155" />
      </mesh>
      <mesh position={[3.3, 3.55, 0.7]}>
        <boxGeometry args={[1.1, 0.75, 0.14]} />
        <meshStandardMaterial
          color={signColor}
          emissive={signColor}
          emissiveIntensity={0.35}
        />
      </mesh>
      <Html position={[0, 3.8, 0]} center distanceFactor={55}>
        <div className={`map-landmark-tag ${badgeClass}`}>
          {displayLabel}
        </div>
      </Html>
    </group>
  );
}

function SchoolLandmark({ position }) {
  return (
    <group position={position}>
      {/* Main school building */}
      <mesh position={[0, 4.2, 0]} castShadow receiveShadow>
        <boxGeometry args={[12, 8.4, 9]} />
        <meshStandardMaterial color="#d48c6a" roughness={0.65} />
      </mesh>
      {/* Roof trim */}
      <mesh position={[0, 8.65, 0]}>
        <boxGeometry args={[12.5, 0.55, 9.5]} />
        <meshStandardMaterial color="#7f3d28" />
      </mesh>
      {/* Entrance portico */}
      <mesh position={[0, 2.1, 4.8]} castShadow>
        <boxGeometry args={[3.4, 4.2, 1.2]} />
        <meshStandardMaterial color="#f1e4d6" />
      </mesh>
      {/* Windows */}
      {[-4, -1.5, 1.5, 4].map((x) => (
        <mesh key={x} position={[x, 5.5, 4.54]}>
          <planeGeometry args={[1.5, 1.7]} />
          <meshStandardMaterial color="#1e3a5f" metalness={0.5} roughness={0.2} />
        </mesh>
      ))}
      <Html position={[0, 10.2, 0]} center distanceFactor={60}>
        <div className="map-landmark-tag landmark-school">SCHOOL</div>
      </Html>
    </group>
  );
}

function MarketShopLandmark({ position }) {
  return (
    <group position={position}>
      <mesh position={[0, 3.2, 0]} castShadow receiveShadow>
        <boxGeometry args={[11, 6.4, 8]} />
        <meshStandardMaterial color="#e2d4bc" roughness={0.7} />
      </mesh>
      {/* Colorful shop awnings */}
      {[-3.4, 0, 3.4].map((x, idx) => (
        <mesh key={x} position={[x, 2.8, 4.4]} rotation={[0.35, 0, 0]} castShadow>
          <boxGeometry args={[3.0, 0.18, 1.4]} />
          <meshStandardMaterial color={idx % 2 === 0 ? "#0f766e" : "#d97706"} />
        </mesh>
      ))}
      <Html position={[0, 7.9, 0]} center distanceFactor={60}>
        <div className="map-landmark-tag landmark-shops">SHOPS &amp; MARKET</div>
      </Html>
    </group>
  );
}

function RickshawVehicle({ startX, lane, speed }) {
  const ref = useRef();

  useFrame((_, delta) => {
    if (!ref.current) return;
    ref.current.position.x += speed * delta;
    if (ref.current.position.x > 65) ref.current.position.x = -65;
    if (ref.current.position.x < -65) ref.current.position.x = 65;
    ref.current.rotation.y = speed >= 0 ? 0 : Math.PI;
  });

  return (
    <group ref={ref} position={[startX, 0.1, lane]}>
      {/* Green lower chassis */}
      <mesh position={[0, 0.55, 0]} castShadow>
        <boxGeometry args={[2.1, 0.72, 1.15]} />
        <meshStandardMaterial color="#15803d" roughness={0.45} metalness={0.2} />
      </mesh>
      {/* Yellow canopy roof */}
      <mesh position={[-0.1, 1.28, 0]} castShadow>
        <boxGeometry args={[1.65, 0.76, 1.1]} />
        <meshStandardMaterial color="#facc15" roughness={0.5} />
      </mesh>
      {/* Front windshield */}
      <mesh position={[0.78, 1.15, 0]} rotation={[0, 0, -0.22]}>
        <boxGeometry args={[0.1, 0.62, 0.96]} />
        <meshStandardMaterial color="#bae6fd" transparent opacity={0.75} />
      </mesh>
      {/* Headlight */}
      <mesh position={[1.08, 0.62, 0]}>
        <sphereGeometry args={[0.12, 10, 10]} />
        <meshStandardMaterial color="#fef08a" emissive="#fde047" emissiveIntensity={1.1} />
      </mesh>
      {/* 3 wheels */}
      {[
        [0.82, 0.22, 0],
        [-0.72, 0.22, 0.56],
        [-0.72, 0.22, -0.56]
      ].map((pos, i) => (
        <mesh key={i} position={pos} rotation={[Math.PI / 2, 0, 0]}>
          <cylinderGeometry args={[0.24, 0.24, 0.16, 12]} />
          <meshStandardMaterial color="#1f2937" />
        </mesh>
      ))}
    </group>
  );
}

/* =====================================================
   ANIMATED 3D WALKING CITIZENS WITH ON-MAP REACTIONS
===================================================== */

const EXPRESSION_META = {
  most_angry: { label: "Most Angry", cls: "mood-most-angry" },
  concerned_review: { label: "Concerned · Review", cls: "mood-concerned" },
  unbothered: { label: "Unbothered", cls: "mood-unbothered" },
  unaffected: { label: "Unaffected", cls: "mood-unaffected" },
  overjoyed: { label: "Overjoyed", cls: "mood-overjoyed" },
  pleased: { label: "Pleased", cls: "mood-positive" },
  appreciative: { label: "Appreciative", cls: "mood-appreciative" },
  neutral: { label: "Neutral", cls: "mood-neutral" }
};

function getExpressionMeta(reactionData, fallbackSentiment = "neutral") {
  const expr = reactionData?.expression;
  if (expr && EXPRESSION_META[expr]) return EXPRESSION_META[expr];
  if (fallbackSentiment === "positive") return EXPRESSION_META.pleased;
  if (fallbackSentiment === "negative") return EXPRESSION_META.most_angry;
  return EXPRESSION_META.neutral;
}

function CitizenAvatar3D({
  actor,
  isSelected,
  isAffected,
  showReaction,
  reactionData,
  onSelect
}) {
  const groupRef = useRef();
  const leftLegRef = useRef();
  const rightLegRef = useRef();
  const leftArmRef = useRef();
  const rightArmRef = useRef();
  const ringRef = useRef();

  const isWalking = actor.mode === "Walking";
  const bodyColor = MODE_COLORS[actor.mode] || "#3b82f6";

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime + actor.phase;
    if (!groupRef.current) return;

    if (isWalking) {
      // Stride along sidewalk path
      if (actor.axis === "x") {
        groupRef.current.position.x += actor.speed * delta;
        if (groupRef.current.position.x > actor.maxBound) {
          groupRef.current.position.x = actor.minBound;
        }
        if (groupRef.current.position.x < actor.minBound) {
          groupRef.current.position.x = actor.maxBound;
        }
        groupRef.current.rotation.y = actor.speed >= 0 ? Math.PI / 2 : -Math.PI / 2;
      } else {
        groupRef.current.position.z += actor.speed * delta;
        if (groupRef.current.position.z > actor.maxBound) {
          groupRef.current.position.z = actor.minBound;
        }
        if (groupRef.current.position.z < actor.minBound) {
          groupRef.current.position.z = actor.maxBound;
        }
        groupRef.current.rotation.y = actor.speed >= 0 ? 0 : Math.PI;
      }

      const swing = Math.sin(t * 7.5) * 0.65;
      if (leftLegRef.current) leftLegRef.current.rotation.x = swing;
      if (rightLegRef.current) rightLegRef.current.rotation.x = -swing;
      if (leftArmRef.current) leftArmRef.current.rotation.x = -swing * 0.75;
      if (rightArmRef.current) rightArmRef.current.rotation.x = swing * 0.75;
      groupRef.current.position.y = Math.abs(Math.sin(t * 7.5)) * 0.08;
    } else {
      // Waiting / reacting near Bus Stop, Rickshaw stand, or Parking zone
      const wave = isAffected ? Math.sin(t * 5.2) * 0.55 : Math.sin(t * 2.1) * 0.08;
      if (leftLegRef.current) leftLegRef.current.rotation.x = 0;
      if (rightLegRef.current) rightLegRef.current.rotation.x = 0;
      if (leftArmRef.current) leftArmRef.current.rotation.x = isAffected ? -1.1 + wave : wave;
      if (rightArmRef.current) rightArmRef.current.rotation.x = isAffected ? -1.1 - wave : -wave;
      groupRef.current.position.y = isAffected ? Math.abs(Math.sin(t * 4.5)) * 0.16 : 0;
    }

    if (ringRef.current) {
      const pulse = 1 + Math.sin(t * 4.0) * 0.16;
      ringRef.current.scale.set(pulse, pulse, 1);
    }
  });

  const sentiment =
    reactionData?.sentiment ||
    (actor.mood === "happy" ? "positive" : isAffected ? "negative" : "neutral");

  return (
    <group
      ref={groupRef}
      position={[actor.x, 0, actor.z]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(actor.citizen);
      }}
    >
      {/* Ground selection / policy-impact pulse ring */}
      {(isSelected || isAffected) && (
        <mesh ref={ringRef} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.09, 0]}>
          <ringGeometry args={[0.68, 0.96, 24]} />
          <meshBasicMaterial
            color={isSelected ? "#facc15" : sentiment === "negative" ? "#ef4444" : "#22c55e"}
            side={THREE.DoubleSide}
          />
        </mesh>
      )}

      {/* Left leg */}
      <group ref={leftLegRef} position={[-0.16, 0.75, 0]}>
        <mesh position={[0, -0.35, 0]} castShadow>
          <boxGeometry args={[0.2, 0.72, 0.22]} />
          <meshStandardMaterial color="#1e293b" />
        </mesh>
      </group>

      {/* Right leg */}
      <group ref={rightLegRef} position={[0.16, 0.75, 0]}>
        <mesh position={[0, -0.35, 0]} castShadow>
          <boxGeometry args={[0.2, 0.72, 0.22]} />
          <meshStandardMaterial color="#1e293b" />
        </mesh>
      </group>

      {/* Torso (color-coded by transport mode) */}
      <mesh position={[0, 1.25, 0]} castShadow>
        <boxGeometry args={[0.56, 0.82, 0.34]} />
        <meshStandardMaterial
          color={bodyColor}
          emissive={isSelected ? bodyColor : "#000000"}
          emissiveIntensity={isSelected ? 0.35 : 0}
        />
      </mesh>

      {/* Left arm */}
      <group ref={leftArmRef} position={[-0.38, 1.56, 0]}>
        <mesh position={[0, -0.32, 0]} castShadow>
          <boxGeometry args={[0.16, 0.66, 0.18]} />
          <meshStandardMaterial color={bodyColor} />
        </mesh>
      </group>

      {/* Right arm */}
      <group ref={rightArmRef} position={[0.38, 1.56, 0]}>
        <mesh position={[0, -0.32, 0]} castShadow>
          <boxGeometry args={[0.16, 0.66, 0.18]} />
          <meshStandardMaterial color={bodyColor} />
        </mesh>
      </group>

      {/* Head */}
      <mesh position={[0, 1.92, 0]} castShadow>
        <sphereGeometry args={[0.26, 14, 14]} />
        <meshStandardMaterial color="#f1c29b" />
      </mesh>

      {/* Floating On-Map Reaction Speech Bubble */}
      {showReaction && reactionData && (() => {
        const exprMeta = getExpressionMeta(reactionData, sentiment);
        const incK = Math.round(Number(actor.citizen.monthly_income || 0) / 1000);
        return (
          <Html position={[0, 3.1, 0]} center distanceFactor={44} zIndexRange={[20, 0]}>
            <div
              className={`map-reaction-bubble bubble-${reactionData.expression || sentiment} ${isSelected ? "bubble-selected" : ""}`}
              onClick={(e) => {
                e.stopPropagation();
                onSelect(actor.citizen);
              }}
            >
              <div className="bubble-header">
                <strong>{actor.citizen.name}</strong>
                <span className="bubble-mode" style={{ background: bodyColor }}>
                  {actor.fromMode && actor.fromMode !== actor.mode
                    ? `${actor.fromMode} → ${actor.mode}`
                    : actor.mode}
                </span>
              </div>
              <div className="bubble-occ">
                {actor.citizen.occupation} · Rs. {incK}k/mo ·{" "}
                <span className={`mood-pill ${exprMeta.cls}`}>
                  {exprMeta.label}
                </span>
              </div>
              <p className="bubble-en">{reactionData.en}</p>
              {reactionData.ur && (
                <p className="bubble-ur" dir="rtl">
                  {reactionData.ur}
                </p>
              )}
            </div>
          </Html>
        );
      })()}
    </group>
  );
}

/* =====================================================
   COMPLETE CITY SCENE (POLICY-REACTIVE)
===================================================== */

function CityScene({
  citizens = [],
  simResults = null,
  lastPolicyResponse = null,
  selectedCitizenId = null,
  mapReactions = {},
  showMapReactions = true,
  onSelectCitizen = () => {}
}) {
  const streetlights = [
    [-55, 0, -10], [-35, 0, -10], [-15, 0, -10],
    [15, 0, -10], [35, 0, -10], [55, 0, -10],
    [-55, 0, 10], [-35, 0, 10], [-15, 0, 10],
    [15, 0, 10], [35, 0, 10], [55, 0, 10]
  ];

  const trees = [
    [-55, 0, -16], [-42, 0, -16], [-27, 0, -16],
    [-12, 0, -16], [12, 0, -16], [27, 0, -16],
    [42, 0, -16], [55, 0, -16],
    [-55, 0, 16], [-42, 0, 16], [-27, 0, 16],
    [-12, 0, 16], [12, 0, 16], [27, 0, 16],
    [42, 0, 16], [55, 0, 16]
  ];

  // Dynamically scale moving buses, rickshaws, and cars from live simulation counts
  const liveDist = useMemo(() => {
    if (lastPolicyResponse?.status === "rejected" && lastPolicyResponse?.proposed_transport) {
      return lastPolicyResponse.proposed_transport;
    }
    return (
      simResults?.transport_current || {
        Bus: 108,
        Walking: 39,
        Rickshaw: 29,
        Other: 24
      }
    );
  }, [simResults, lastPolicyResponse]);

  const policyMood = useMemo(() => {
    if (!lastPolicyResponse) return "neutral";
    if (lastPolicyResponse.status === "rejected") return "angry";
    const customSentiment = lastPolicyResponse.fairness?.sentiment;
    if (customSentiment === "positive") return "happy";
    if (customSentiment === "negative") return "angry";
    if (Number(lastPolicyResponse.new_fare) < Number(lastPolicyResponse.old_fare)) return "happy";
    if (Number(lastPolicyResponse.new_fare) > Number(lastPolicyResponse.old_fare)) return "angry";
    return "neutral";
  }, [lastPolicyResponse]);

  const policyStressed = policyMood === "angry";

  const dynamicVehicles = useMemo(() => {
    const baseBus = Math.round((liveDist.Bus || 80) / 40);
    const busCount = Math.max(
      1,
      Math.min(4, baseBus + (policyMood === "happy" ? 1 : 0))
    );
    const carCount = Math.max(2, Math.min(4, Math.round((liveDist.Other || 24) / 10) + 1));
    const list = [];
    for (let i = 0; i < busCount; i++) {
      list.push({
        key: `bus-${i}`,
        type: "bus",
        startX: -55 + i * 32,
        lane: i % 2 === 0 ? 5.3 : -5.3,
        speed: i % 2 === 0 ? 3.2 : -3.0,
        height: 2.4
      });
    }
    for (let i = 0; i < carCount; i++) {
      list.push({
        key: `car-${i}`,
        type: "car",
        startX: -48 + i * 28,
        lane: i % 2 === 0 ? -2.4 : 2.4,
        speed: i % 2 === 0 ? 4.6 : -4.2,
        height: 1.35
      });
    }
    return list;
  }, [liveDist, policyMood]);

  const dynamicRickshaws = useMemo(() => {
    const count = Math.max(2, Math.min(5, Math.round((liveDist.Rickshaw || 29) / 12)));
    return Array.from({ length: count }).map((_, i) => ({
      key: `rickshaw-${i}`,
      startX: -40 + i * 24,
      lane: i % 2 === 0 ? 3.9 : -3.9,
      speed: i % 2 === 0 ? 3.6 : -3.4
    }));
  }, [liveDist]);

  // Build 24 animated 3D citizen avatars reflecting real dataset & target-scoped policy changes
  const changeById = useMemo(() => {
    const map = {};
    for (const ch of lastPolicyResponse?.citizen_changes || []) {
      map[ch.citizen_id] = ch;
    }
    return map;
  }, [lastPolicyResponse]);

  const targetScope = lastPolicyResponse?.fairness?.target_scope || "all_society";
  const affectedIdSet = useMemo(() => {
    const ids = lastPolicyResponse?.fairness?.affected_citizen_ids;
    if (Array.isArray(ids) && ids.length > 0) {
      return new Set(ids.map((id) => Number(id)));
    }
    return null;
  }, [lastPolicyResponse]);

  const citizenActors = useMemo(() => {
    if (!citizens.length) return [];

    // Prioritize selected citizen, citizens with live map reactions, switched citizens, and targeted society
    const picked = [];
    const seen = new Set();
    const add = (c) => {
      if (!c || seen.has(c.citizen_id) || picked.length >= 24) return;
      seen.add(c.citizen_id);
      picked.push(c);
    };

    const sel = citizens.find((c) => c.citizen_id === selectedCitizenId);
    add(sel);
    Object.keys(mapReactions).forEach((idStr) => {
      const c = citizens.find((x) => x.citizen_id === Number(idStr));
      add(c);
    });
    Object.keys(changeById).forEach((idStr) => {
      const c = citizens.find((x) => x.citizen_id === Number(idStr));
      add(c);
    });
    if (affectedIdSet && targetScope !== "all_society") {
      citizens.filter((c) => affectedIdSet.has(c.citizen_id)).slice(0, 10).forEach(add);
    }

    // Balance visible walkers, bus users, rickshaw users, and rideshare users on the map
    const desiredWalkers = Math.max(
      6,
      Math.min(14, Math.round(((liveDist.Walking || 39) / 200) * 28) + (policyStressed && targetScope === "all_society" ? 4 : 0))
    );
    citizens.filter((c) => c.transport === "Walking").slice(0, desiredWalkers).forEach(add);
    citizens.filter((c) => c.transport === "Bus").slice(0, 8).forEach(add);
    citizens.filter((c) => c.transport === "Rickshaw").slice(0, 4).forEach(add);
    citizens.forEach(add);

    let walkIdx = 0;
    let busIdx = 0;
    let rickIdx = 0;
    let otherIdx = 0;

    return picked.map((citizen, idx) => {
      const change = changeById[citizen.citizen_id];
      const inTargetSociety =
        !lastPolicyResponse
          ? false
          : targetScope === "all_society" || !affectedIdSet
            ? true
            : affectedIdSet.has(citizen.citizen_id);

      const proposedOverBudget =
        inTargetSociety &&
        lastPolicyResponse?.status === "rejected" &&
        citizen.transport === "Bus" &&
        Number(lastPolicyResponse.new_fare) * 2 > Number(citizen.daily_budget || 100);

      // Visually illustrate walking switch when a citizen switched OR was priced out in proposed scenario
      const effectiveMode = change
        ? change.to_mode
        : proposedOverBudget && idx % 2 === 0
          ? "Walking"
          : citizen.transport || "Bus";

      let x = 0;
      let z = 9.2;
      let axis = "x";
      let speed = 2.1;
      let minBound = -56;
      let maxBound = 56;

      if (effectiveMode === "Walking") {
        const laneChoice = walkIdx % 4;
        if (laneChoice === 0) {
          x = -46 + (walkIdx * 11) % 92;
          z = -9.4;
          axis = "x";
          speed = 2.2 + (walkIdx % 3) * 0.35;
        } else if (laneChoice === 1) {
          x = 46 - (walkIdx * 11) % 92;
          z = 9.4;
          axis = "x";
          speed = -(2.1 + (walkIdx % 3) * 0.3);
        } else if (laneChoice === 2) {
          x = -9.4;
          z = -38 + (walkIdx * 9) % 76;
          axis = "z";
          speed = 2.0 + (walkIdx % 2) * 0.4;
          minBound = -44;
          maxBound = 44;
        } else {
          x = 9.4;
          z = 38 - (walkIdx * 9) % 76;
          axis = "z";
          speed = -(2.0 + (walkIdx % 2) * 0.35);
          minBound = -44;
          maxBound = 44;
        }
        walkIdx += 1;
      } else if (effectiveMode === "Bus") {
        // Cluster around the 2 bus stops
        const stopA = busIdx % 2 === 0;
        const offset = (Math.floor(busIdx / 2) - 1.5) * 1.65;
        x = (stopA ? -25 : 25) + offset;
        z = stopA ? -11.4 : 11.4;
        busIdx += 1;
      } else if (effectiveMode === "Rickshaw") {
        x = (rickIdx % 2 === 0 ? 33 : -33) + (rickIdx - 1) * 1.8;
        z = rickIdx % 2 === 0 ? -12.6 : 12.6;
        rickIdx += 1;
      } else {
        x = (otherIdx % 2 === 0 ? -22 : 22) + (otherIdx - 1) * 2.1;
        z = otherIdx % 2 === 0 ? -29.5 : 29.5;
        otherIdx += 1;
      }

      const happyBeneficiary = inTargetSociety && policyMood === "happy" && (targetScope !== "all_society" || effectiveMode === "Bus");
      const isTargetedAffected =
        inTargetSociety &&
        (Boolean(change) ||
          proposedOverBudget ||
          happyBeneficiary ||
          (targetScope !== "all_society" && policyMood !== "neutral") ||
          Boolean(mapReactions[citizen.citizen_id]));

      return {
        citizen,
        mode: effectiveMode,
        fromMode: change?.from_mode || (proposedOverBudget ? "Bus" : citizen.baseline_transport),
        affected: isTargetedAffected,
        mood: !inTargetSociety ? "neutral" : happyBeneficiary ? "happy" : policyStressed ? "angry" : "neutral",
        x,
        z,
        axis,
        speed,
        minBound,
        maxBound,
        phase: idx * 0.9
      };
    });
  }, [citizens, selectedCitizenId, mapReactions, changeById, liveDist, lastPolicyResponse, policyStressed, policyMood, targetScope, affectedIdSet]);

  return (
    <>
      <color attach="background" args={["#aab9c5"]} />
      <fog attach="fog" args={["#aab9c5", 95, 175]} />

      <ambientLight intensity={0.55} />

      <hemisphereLight
        skyColor="#dcecff"
        groundColor="#59614f"
        intensity={1.25}
      />

      <directionalLight
        position={[35, 55, 25]}
        intensity={2.1}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-left={-85}
        shadow-camera-right={85}
        shadow-camera-top={85}
        shadow-camera-bottom={-85}
        shadow-bias={-0.0003}
      />

      <CityRoads />

      {cityBuildings.map((b, i) => (
        <CityBuilding
          key={i}
          position={[b[0], 0, b[1]]}
          width={b[2]}
          depth={b[3]}
          height={b[4]}
          color={b[5]}
          glass={b[6]}
          style={b[7]}
        />
      ))}

      {/* Key Urban Policy Landmarks */}
      <BusStop3D position={[-25, 0, -12.2]} rotationY={0} label="BUS STOP A" mood={policyMood} />
      <BusStop3D position={[25, 0, 12.2]} rotationY={Math.PI} label="BUS STOP B" mood={policyMood} />
      <SchoolLandmark position={[-38, 0, -34]} />
      <MarketShopLandmark position={[38, 0, -34]} />

      <GreenSpace position={[-62, 0, -34]} width={12} depth={13} />
      <GreenSpace position={[62, 0, 34]} width={12} depth={13} />
      <GreenSpace position={[-62, 0, 34]} width={12} depth={13} />

      {trees.map((position, i) => (
        <RealisticTree
          key={i}
          position={position}
          scale={0.65 + (i % 3) * 0.12}
        />
      ))}

      {streetlights.map((position, i) => (
        <CityStreetlight key={i} position={position} />
      ))}

      <TrafficSignal position={[9, 0, -9]} />
      <TrafficSignal position={[-9, 0, 9]} />

      <ParkingArea position={[-22, 0, -34]} />
      <ParkingArea position={[22, 0, 34]} />

      <CityBench position={[-60, 0, -12]} />
      <CityBench position={[60, 0, 12]} />

      {/* Dynamic Policy-Reactive Buses & Cars */}
      {dynamicVehicles.map((vehicle) => (
        <TrafficVehicle
          key={vehicle.key}
          url={vehicle.type === "bus" ? "/models/bus.glb" : "/models/car.glb"}
          startX={vehicle.startX}
          lane={vehicle.lane}
          speed={vehicle.speed}
          height={vehicle.height}
        />
      ))}

      {/* Dynamic Policy-Reactive Auto-Rickshaws */}
      {dynamicRickshaws.map((rickshaw) => (
        <RickshawVehicle
          key={rickshaw.key}
          startX={rickshaw.startX}
          lane={rickshaw.lane}
          speed={rickshaw.speed}
        />
      ))}

      {/* Animated 3D Walking & Commuting Citizens + Floating Reactions */}
      {citizenActors.map((actor) => {
        const cid = actor.citizen.citizen_id;
        const reaction = mapReactions[cid];
        const isSelected = cid === selectedCitizenId;
        return (
          <CitizenAvatar3D
            key={cid}
            actor={actor}
            isSelected={isSelected}
            isAffected={actor.affected}
            showReaction={showMapReactions && Boolean(reaction)}
            reactionData={reaction}
            onSelect={onSelectCitizen}
          />
        );
      })}

      <OrbitControls
        makeDefault
        enableDamping
        dampingFactor={0.06}
        enablePan
        enableZoom
        minDistance={22}
        maxDistance={115}
        maxPolarAngle={Math.PI / 2.08}
        target={[0, 4, 0]}
      />
    </>
  );
}

function CityLoading() {
  return (
    <Html center>
      <div className="city-loading">
        Building your city environment...
      </div>
    </Html>
  );
}

/* =====================================================
   FALLBACK DEMO CITIZENS (used only if backend is offline)
===================================================== */

const fallbackCitizens = [
  {
    citizen_id: 1,
    name: "Ali Ahmed",
    age: 22,
    occupation: "University Student",
    monthly_income: 15000,
    daily_budget: 100,
    transport: "Bus",
    baseline_transport: "Bus",
    personality: "Budget-conscious",
    family_status: "Lives with parents",
    daily_routine: "Travels to university daily",
    reaction: "The increased bus fare will make my daily travel more expensive."
  },
  {
    citizen_id: 2,
    name: "Sara Khan",
    age: 29,
    occupation: "School Teacher",
    monthly_income: 35000,
    daily_budget: 140,
    transport: "Bus",
    baseline_transport: "Bus",
    personality: "Practical",
    family_status: "Small family",
    daily_routine: "Travels to school every morning",
    reaction: "I may need to adjust my monthly budget because of the new fare."
  },
  {
    citizen_id: 3,
    name: "Usman Malik",
    age: 35,
    occupation: "Office Worker",
    monthly_income: 55000,
    daily_budget: 200,
    transport: "Car",
    baseline_transport: "Car",
    personality: "Convenience-focused",
    family_status: "Married",
    daily_routine: "Commutes to office by car",
    reaction: "The policy may not affect my daily travel directly."
  }
];

/* =====================================================
   POLICY DATA
===================================================== */

const initialPolicies = [
  /* TRANSPORTATION */
  {
    id: 1,
    name: "Public Bus Fare",
    category: "Transportation",
    targetLabel: "All Society",
    description:
      "Adjust the one-way public bus ticket price (daily return commute = fare × 2). Affects all society via ML models + CSP Gate.",
    value: 50,
    originalValue: 50,
    unit: "Rs.",
    unitPos: "prefix",
    direction: "lower_is_better",
    min: 10,
    max: 200,
    step: 5
  },
  {
    id: 2,
    name: "Free Public Transport",
    category: "Transportation",
    targetLabel: "All Society",
    description:
      "Subsidize citywide public bus fares up to 100% free transit for all citizens.",
    value: 0,
    originalValue: 0,
    unit: "%",
    unitPos: "suffix",
    direction: "higher_is_better",
    min: 0,
    max: 100,
    step: 10
  },
  {
    id: 3,
    name: "Rickshaw Fare Cap",
    category: "Transportation",
    targetLabel: "Rickshaw & Drivers",
    description:
      "Set the maximum one-way auto-rickshaw fare cap — affects Rickshaw commuters and Drivers only.",
    value: 120,
    originalValue: 120,
    unit: "Rs.",
    unitPos: "prefix",
    direction: "lower_is_better",
    min: 40,
    max: 200,
    step: 10
  },
  {
    id: 4,
    name: "Fuel Tax Surcharge",
    category: "Transportation",
    targetLabel: "All Society",
    description:
      "Adjust the citywide fuel surcharge affecting prices and travel across all society.",
    value: 10,
    originalValue: 10,
    unit: "Rs.",
    unitPos: "prefix",
    direction: "lower_is_better",
    min: 0,
    max: 100,
    step: 5
  },
  /* EDUCATION */
  {
    id: 5,
    name: "Student Bus Subsidy",
    category: "Education",
    targetLabel: "Students Only",
    description:
      "Provide discounted monthly transit passes exclusively for Students.",
    value: 0,
    originalValue: 0,
    unit: "%",
    unitPos: "suffix",
    direction: "higher_is_better",
    min: 0,
    max: 100,
    step: 10
  },
  {
    id: 6,
    name: "School Timing",
    category: "Education",
    targetLabel: "Students Only",
    description:
      "Adjust daily school timing hours — affects Students only (increasing hours raises student fatigue/anger; reducing hours brings relief).",
    value: 6,
    originalValue: 6,
    unit: " hrs",
    unitPos: "suffix",
    direction: "lower_is_better",
    min: 4,
    max: 10,
    step: 0.5
  },
  /* ENVIRONMENT */
  {
    id: 7,
    name: "Green Walking Lanes",
    category: "Environment",
    targetLabel: "Walkers & Eco",
    description:
      "Build shaded pedestrian corridors — affects Walkers and short-distance eco commuters.",
    value: 0,
    originalValue: 0,
    unit: "%",
    unitPos: "suffix",
    direction: "higher_is_better",
    min: 0,
    max: 100,
    step: 10
  },
  {
    id: 8,
    name: "Congestion Pollution Fee",
    category: "Environment",
    targetLabel: "Road Vehicles",
    description:
      "Charge a peak-hour vehicle congestion & emissions fee — affects road vehicle commuters (excludes walkers).",
    value: 0,
    originalValue: 0,
    unit: "Rs.",
    unitPos: "prefix",
    direction: "lower_is_better",
    min: 0,
    max: 100,
    step: 5
  },
  /* SAFETY */
  {
    id: 9,
    name: "Evening Street Lighting",
    category: "Safety",
    targetLabel: "Evening & Shift",
    description:
      "Upgrade LED street lighting and safe crosswalks — affects Evening, Shift, and Healthcare commuters only.",
    value: 20,
    originalValue: 20,
    unit: "%",
    unitPos: "suffix",
    direction: "higher_is_better",
    min: 0,
    max: 100,
    step: 10
  },
  {
    id: 10,
    name: "Accessible Bus Support",
    category: "Safety",
    targetLabel: "Accessibility-Need",
    description:
      "Expand low-floor accessible buses and trained attendants — affects Accessibility-Need citizens only.",
    value: 0,
    originalValue: 0,
    unit: "%",
    unitPos: "suffix",
    direction: "higher_is_better",
    min: 0,
    max: 100,
    step: 10
  },
  /* OTHER */
  {
    id: 11,
    name: "Electricity Peak Tariff",
    category: "Other",
    targetLabel: "All Society",
    description:
      "Adjust citywide peak-hour electricity tariff impacting all households and businesses across society.",
    value: 25,
    originalValue: 25,
    unit: "Rs.",
    unitPos: "prefix",
    direction: "lower_is_better",
    min: 10,
    max: 120,
    step: 5
  },
  {
    id: 12,
    name: "Low-Income Commute Stipend",
    category: "Other",
    targetLabel: "Low-Income Only",
    description:
      "Monthly mobility allowance supporting Low-Income and Unemployed citizens only.",
    value: 0,
    originalValue: 0,
    unit: "%",
    unitPos: "suffix",
    direction: "higher_is_better",
    min: 0,
    max: 100,
    step: 10
  }
];

function formatPolicyValue(policy, val) {
  if (val === undefined || val === null) return "Not applied yet";
  if (!policy?.unit) return String(val);
  return policy.unitPos === "suffix" ? `${val}${policy.unit}` : `${policy.unit} ${val}`;
}

const categoryIcons = {
  Transportation: Bus,
  Environment: Leaf,
  Education: GraduationCap,
  Safety: ShieldCheck,
  Other: SlidersHorizontal
};

/* =====================================================
   MAIN APP
===================================================== */

function App() {
  const [policies, setPolicies] = useState(initialPolicies);
  const [selectedPolicyId, setSelectedPolicyId] = useState(1);
  const [policyCategoryFilter, setPolicyCategoryFilter] = useState("All");
  const [appliedValues, setAppliedValues] = useState({ 1: 50 });
  const [showAddPolicy, setShowAddPolicy] = useState(false);

  const [newPolicy, setNewPolicy] = useState({
    name: "",
    category: "Transportation",
    description: "",
    value: "10"
  });

  // Live backend state
  const [backendOnline, setBackendOnline] = useState(false);
  const [health, setHealth] = useState(null);
  const [citizens, setCitizens] = useState(fallbackCitizens);
  const [citizenSearch, setCitizenSearch] = useState("");
  const [transportFilter, setTransportFilter] = useState("All");
  const [selectedCitizenId, setSelectedCitizenId] = useState(1);
  const [selectedProfile, setSelectedProfile] = useState(null);
  const [loadingProfile, setLoadingProfile] = useState(false);

  const [simResults, setSimResults] = useState(null);
  const [lastPolicyResponse, setLastPolicyResponse] = useState(null);
  const [status, setStatus] = useState("Connecting to Policy City backend...");
  const [isApplying, setIsApplying] = useState(false);
  const [simulationCount, setSimulationCount] = useState(0);

  // Bilingual AI Citizen Chat state
  const [chatInput, setChatInput] = useState("");
  const [chatHistoryByCitizen, setChatHistoryByCitizen] = useState({});
  const [isChatLoading, setIsChatLoading] = useState(false);

  // Active sidebar tab ("dashboard" | "city" | "policy" | "citizens" | "impact" | "experiments")
  const [activeTab, setActiveTab] = useState("dashboard");

  // On-map 3D citizen reaction bubbles state
  const [mapReactions, setMapReactions] = useState({});
  const [showMapReactions, setShowMapReactions] = useState(true);

  // Experiments & Self-Improvement state
  const [comparison, setComparison] = useState(null);
  const [improvementResult, setImprovementResult] = useState(null);
  const [cspExperimentResult, setCspExperimentResult] = useState(null);
  const [isRunningImprovement, setIsRunningImprovement] = useState(false);
  const [isRunningCspExp, setIsRunningCspExp] = useState(false);

  const selectedPolicy =
    policies.find((policy) => policy.id === selectedPolicyId) || policies[0];
  const selectedValue = selectedPolicy?.value ?? 0;
  const appliedValue = selectedPolicy ? appliedValues[selectedPolicy.id] : undefined;
  const hasBeenApplied = appliedValue !== undefined && appliedValue !== null;

  const buildingCount = cityBuildings.length;
  const vehicleCount = vehicleData.length;

  const loadSelectedProfile = async (cid, includeReaction = true) => {
    setLoadingProfile(true);
    try {
      const profile = await fetchCitizenProfile(cid, includeReaction);
      setSelectedProfile(profile);
      if (profile?.reaction && typeof profile.reaction === "object") {
        setMapReactions((prev) => ({
          ...prev,
          [cid]: {
            en: profile.reaction.reaction_en || profile.reaction.reaction,
            ur: profile.reaction.reaction_ur || "",
            sentiment: profile.reaction.sentiment || "neutral",
            expression: profile.reaction.expression || "neutral",
            income_tier: profile.reaction.income_tier || "middle_income"
          }
        }));
      }
    } catch {
      setSelectedProfile(null);
    } finally {
      setLoadingProfile(false);
    }
  };

  // Populate live 3D map bubbles scoped strictly to the policy's target society:
  // - All-Society policy (e.g. Bus Fare): 1 Student, 1 Low-Income, 1 Middle-Income, 1 High-Income
  // - Targeted policy (e.g. School Timing -> Students Only): up to 4 citizens FROM that affected group ONLY
  const refreshMapReactionsForPolicy = async (citizenList, policyRes, oldFare, newFare) => {
    const switchedIds = new Set((policyRes?.citizen_changes || []).map((ch) => ch.citizen_id));
    const targetScope = policyRes?.fairness?.target_scope || "all_society";
    const affectedIdsArr = policyRes?.fairness?.affected_citizen_ids;
    const affectedIdSet =
      Array.isArray(affectedIdsArr) && affectedIdsArr.length > 0
        ? new Set(affectedIdsArr.map((id) => Number(id)))
        : null;

    const pool =
      targetScope !== "all_society" && affectedIdSet
        ? citizenList.filter((c) => affectedIdSet.has(c.citizen_id))
        : citizenList;

    const chosen = [];
    const seen = new Set();
    const pickFirst = (predicate) => {
      const switchedMatch = pool.find(
        (c) => !seen.has(c.citizen_id) && switchedIds.has(c.citizen_id) && predicate(c)
      );
      const anyMatch =
        switchedMatch || pool.find((c) => !seen.has(c.citizen_id) && predicate(c));
      if (anyMatch && chosen.length < 4) {
        seen.add(anyMatch.citizen_id);
        chosen.push(anyMatch);
      }
    };

    if (targetScope === "all_society") {
      // 1. Student (most angry on hike / overjoyed on relief)
      pickFirst((c) => String(c.occupation).toLowerCase() === "student");
      // 2. Low-Income non-student (<= Rs. 25,000/mo — most angry on hike)
      pickFirst((c) => String(c.occupation).toLowerCase() !== "student" && Number(c.monthly_income) <= 25000);
      // 3. Middle-Income (Rs. 25,001–65,000/mo — concerned review & suggestions)
      pickFirst((c) => Number(c.monthly_income) > 25000 && Number(c.monthly_income) <= 65000);
      // 4. High-Income / Wealthy (> Rs. 65,000/mo — least bothered, calm expression)
      pickFirst((c) => Number(c.monthly_income) > 65000);
    } else {
      // Targeted policy: pick affected citizens ONLY (with socioeconomic diversity inside that cohort if present)
      pickFirst((c) => String(c.occupation).toLowerCase() === "student");
      pickFirst((c) => Number(c.monthly_income) <= 25000);
      pickFirst((c) => Number(c.monthly_income) > 25000 && Number(c.monthly_income) <= 65000);
      pickFirst((c) => Number(c.monthly_income) > 65000);
      pool.forEach((c) => {
        if (!seen.has(c.citizen_id) && chosen.length < 4) {
          seen.add(c.citizen_id);
          chosen.push(c);
        }
      });
    }

    if (chosen.length === 0) {
      citizenList.slice(0, 4).forEach((c) => {
        if (!seen.has(c.citizen_id) && chosen.length < 4) {
          seen.add(c.citizen_id);
          chosen.push(c);
        }
      });
    }

    const policyLabel = policyRes?.policy || "Public Bus Fare";
    const nextReactions = {};
    await Promise.all(
      chosen.map(async (c) => {
        try {
          if (policyRes?.status === "applied") {
            const prof = await fetchCitizenProfile(c.citizen_id, true);
            if (prof?.reaction && typeof prof.reaction === "object") {
              nextReactions[c.citizen_id] = {
                en: prof.reaction.reaction_en || prof.reaction.reaction,
                ur: prof.reaction.reaction_ur || "",
                sentiment: prof.reaction.sentiment || "neutral",
                expression: prof.reaction.expression || "neutral",
                income_tier: prof.reaction.income_tier || "middle_income"
              };
              return;
            }
          }
          // When CSP blocked the policy (or before a policy commits), ask the live citizen agent directly!
          const prompt =
            policyRes?.status === "rejected"
              ? `The city proposed raising ${policyLabel} from ${oldFare} to ${newFare} (blocked by CSP fairness gate). How do you react?`
              : newFare < oldFare
                ? `Great news: the city lowered ${policyLabel} from ${oldFare} to ${newFare}. How do you feel?`
                : `The city increased ${policyLabel} from ${oldFare} to ${newFare}. What is your reaction?`;
          const chatRes = await chatWithCitizen(c.citizen_id, prompt, []);
          nextReactions[c.citizen_id] = {
            en: chatRes.details?.reply_en || chatRes.reply,
            ur: chatRes.details?.reply_ur || "",
            sentiment: chatRes.details?.sentiment || "neutral",
            expression: chatRes.details?.expression || "neutral",
            income_tier: chatRes.details?.income_tier || "middle_income"
          };
        } catch {
          nextReactions[c.citizen_id] = {
            en: `[Simulated] ${policyLabel} (${oldFare} → ${newFare}) affects my ${c.transport} commute.`,
            ur: `[نقلی ردعمل] '${policyLabel}' (${oldFare} سے ${newFare}) میرے سفر پر اثر انداز ہے۔`,
            sentiment: newFare > oldFare ? "negative" : "positive",
            expression: newFare > oldFare ? "most_angry" : "pleased",
            income_tier: "middle_income"
          };
        }
      })
    );
    setMapReactions(nextReactions);
    setShowMapReactions(true);
  };

  // Initial load from live FastAPI backend
  useEffect(() => {
    let active = true;

    async function bootstrap() {
      try {
        const [h, cList, sim, comp] = await Promise.all([
          fetchHealth(),
          fetchCitizens(),
          fetchSimulationResults(),
          fetchExperimentComparison().catch(() => null)
        ]);
        if (!active) return;

        setBackendOnline(true);
        setHealth(h);
        if (Array.isArray(cList) && cList.length > 0) {
          setCitizens(cList);
          const firstBus = cList.find((c) => c.occupation === "Student") || cList[0];
          setSelectedCitizenId(firstBus.citizen_id);
          loadSelectedProfile(firstBus.citizen_id, true);
        }
        setSimResults(sim);
        setSimulationCount(sim?.policies_applied ?? 0);
        if (sim?.current_fare != null) {
          setPolicies((prev) =>
            prev.map((p) =>
              p.id === 1
                ? { ...p, value: sim.current_fare, originalValue: sim.baseline_fare ?? 50 }
                : p
            )
          );
          setAppliedValues((prev) => ({ ...prev, 1: sim.current_fare }));
        }
        if (sim?.last_policy) {
          setLastPolicyResponse(sim.last_policy);
        }
        if (comp) {
          setComparison(comp);
        }
        setStatus(
          `Connected to live backend (${h.engine}, ${h.total_citizens} synthetic citizens loaded).`
        );
      } catch (err) {
        if (!active) return;
        setBackendOnline(false);
        setStatus(
          `Backend offline (${err.message}). Showing fallback frontend demo — start uvicorn on port 8000 for live ML & AI agents.`
        );
      }
    }

    bootstrap();
    return () => {
      active = false;
    };
  }, []);

  const selectedCitizen = useMemo(() => {
    const base =
      citizens.find((c) => c.citizen_id === selectedCitizenId) || citizens[0];
    if (selectedProfile && selectedProfile.citizen_id === base?.citizen_id) {
      return { ...base, ...selectedProfile };
    }
    return base;
  }, [citizens, selectedCitizenId, selectedProfile]);

  const filteredCitizens = useMemo(() => {
    const q = citizenSearch.trim().toLowerCase();
    return citizens.filter((c) => {
      if (transportFilter !== "All" && c.transport !== transportFilter) {
        return false;
      }
      if (!q) return true;
      return (
        String(c.name || "").toLowerCase().includes(q) ||
        String(c.occupation || "").toLowerCase().includes(q) ||
        String(c.citizen_id).includes(q)
      );
    });
  }, [citizens, citizenSearch, transportFilter]);

  const handleSelectCitizen = (citizen) => {
    setSelectedCitizenId(citizen.citizen_id);
    if (backendOnline) {
      loadSelectedProfile(citizen.citizen_id, true);
    }
  };

  /* UPDATE POLICY VALUE */

  const updateSelectedValue = (value, targetPolicyId = selectedPolicyId) => {
    const numberValue = Number(value);
    if (!Number.isFinite(numberValue)) return;

    setPolicies((previous) =>
      previous.map((policy) =>
        policy.id === targetPolicyId
          ? { ...policy, value: numberValue }
          : policy
      )
    );
  };

  /* APPLY POLICY (LIVE FASTAPI ML + CSP GATE) */

  const applyPolicy = async (overridePolicyId = null) => {
    const targetId = overridePolicyId ?? selectedPolicyId;
    const targetPolicy = policies.find((p) => p.id === targetId) || selectedPolicy;
    if (!targetPolicy || isApplying) return;

    const value = Number(targetPolicy.value);
    if (!Number.isFinite(value) || value < targetPolicy.min) {
      setStatus("Please enter a valid policy value.");
      return;
    }
    if (value > targetPolicy.max) {
      setStatus(`Value cannot be greater than ${targetPolicy.max}.`);
      return;
    }

    if (backendOnline) {
      setIsApplying(true);
      try {
        let res;
        let oldVal;
        if (targetPolicy.id === 1) {
          oldVal = Number(simResults?.current_fare ?? appliedValues[1] ?? 50);
          setStatus(
            `Evaluating bus fare Rs. ${oldVal} → Rs. ${value} with ML models & CSP Safety Gate...`
          );
          res = await applyBusFarePolicy(oldVal, value);
          setAppliedValues((prev) => ({ ...prev, 1: res.current_fare }));
        } else {
          const prevApplied = appliedValues[targetPolicy.id];
          oldVal =
            prevApplied !== undefined && prevApplied !== null
              ? Number(prevApplied)
              : Number(targetPolicy.originalValue ?? 0);
          setStatus(
            `Applying "${targetPolicy.name}" (${oldVal} → ${value}) across 200 citizens...`
          );
          res = await applyCustomPolicy({
            policyName: targetPolicy.name,
            category: targetPolicy.category,
            description: targetPolicy.description,
            oldValue: oldVal,
            newValue: value,
            direction: targetPolicy.direction || "auto"
          });
          setAppliedValues((prev) => ({ ...prev, [targetPolicy.id]: value }));
        }

        setLastPolicyResponse(res);

        const [updatedSim, updatedCitizens] = await Promise.all([
          fetchSimulationResults(),
          fetchCitizens()
        ]);
        setSimResults(updatedSim);
        setCitizens(updatedCitizens);
        setSimulationCount(updatedSim?.policies_applied ?? simulationCount + 1);

        if (selectedCitizenId != null) {
          loadSelectedProfile(selectedCitizenId, true);
        }

        // Trigger live floating English+Urdu reaction bubbles right on the 3D map
        refreshMapReactionsForPolicy(updatedCitizens, res, oldVal, value);

        if (res.status === "rejected") {
          setStatus(
            `CSP Gate BLOCKED "${targetPolicy.name}" (${oldVal} → ${value}): ${res.message} (${res.csp_detected} violation(s) detected).`
          );
        } else {
          setStatus(
            `Applied "${targetPolicy.name}" (${res.engine}): ${res.message} CSP violations: ${res.csp_violations}.`
          );
        }
      } catch (err) {
        setStatus(`Policy request failed: ${err.message}`);
      } finally {
        setIsApplying(false);
      }
      return;
    }

    // Offline fallback mode
    setAppliedValues((previous) => ({
      ...previous,
      [targetId]: value
    }));
    setSimulationCount((count) => count + 1);
    setStatus(`"${targetPolicy.name}" applied in offline demo mode.`);
  };

  /* RESET POLICY */

  const resetPolicy = async (overridePolicyId = null) => {
    const targetId = overridePolicyId ?? selectedPolicyId;
    const targetPolicy = policies.find((p) => p.id === targetId) || selectedPolicy;
    if (!targetPolicy || isApplying) return;

    if (backendOnline) {
      setIsApplying(true);
      setStatus("Resetting city simulation to baseline...");
      try {
        const sim = await resetSimulation(false);
        const updatedCitizens = await fetchCitizens();
        setSimResults(sim);
        setCitizens(updatedCitizens);
        setLastPolicyResponse(null);
        setMapReactions({});
        setSimulationCount(sim?.policies_applied ?? 0);
        const baseFare = sim?.baseline_fare ?? 50;
        setPolicies((previous) =>
          previous.map((policy) =>
            policy.id === targetPolicy.id
              ? { ...policy, value: policy.id === 1 ? baseFare : policy.originalValue }
              : policy
          )
        );
        setAppliedValues((previous) => ({
          ...previous,
          [targetPolicy.id]: targetPolicy.id === 1 ? baseFare : null
        }));
        if (selectedCitizenId != null) {
          loadSelectedProfile(selectedCitizenId, true);
        }
        setStatus(`City simulation reset to baseline (Bus Fare Rs. ${baseFare}).`);
      } catch (err) {
        setStatus(`Reset failed: ${err.message}`);
      } finally {
        setIsApplying(false);
      }
      return;
    }

    const originalValue = selectedPolicy.originalValue;
    setPolicies((previous) =>
      previous.map((policy) =>
        policy.id === selectedPolicyId
          ? { ...policy, value: originalValue }
          : policy
      )
    );
    setAppliedValues((previous) => ({
      ...previous,
      [selectedPolicyId]: originalValue
    }));
    setStatus(`"${selectedPolicy.name}" has been reset to its original value.`);
  };

  /* LIVE CITIZEN CHAT (POST /api/agent/chat) */

  const handleSendChat = async (event) => {
    event.preventDefault();
    const message = chatInput.trim();
    if (!message || !selectedCitizen || isChatLoading) return;

    const cid = selectedCitizen.citizen_id;
    const prevTurns = chatHistoryByCitizen[cid] || [];
    setChatInput("");
    setIsChatLoading(true);

    try {
      if (!backendOnline) {
        throw new Error("Backend is offline. Start FastAPI on port 8000 for live AI chat.");
      }
      const apiHistory = prevTurns.flatMap((t) => [
        { role: "user", content: t.user },
        { role: "citizen", content: t.reply_en || t.reply }
      ]);
      const res = await chatWithCitizen(cid, message, apiHistory);
      setChatHistoryByCitizen((prev) => ({
        ...prev,
        [cid]: [
          ...prevTurns,
          {
            user: message,
            reply: res.reply,
            reply_en: res.details?.reply_en || res.reply,
            reply_ur: res.details?.reply_ur || "",
            sentiment: res.details?.sentiment || "neutral"
          }
        ]
      }));
    } catch (err) {
      setChatHistoryByCitizen((prev) => ({
        ...prev,
        [cid]: [
          ...prevTurns,
          {
            user: message,
            reply: `Error: ${err.message}`,
            reply_en: `Error: ${err.message}`,
            reply_ur: "",
            sentiment: "negative"
          }
        ]
      }));
    } finally {
      setIsChatLoading(false);
    }
  };

  /* SELF-IMPROVEMENT & CSP EXPERIMENT TRIGGERS */

  const handleRunImprovement = async () => {
    if (!backendOnline || isRunningImprovement) return;
    setIsRunningImprovement(true);
    setStatus("Running Member 2 Self-Improvement loop (Reflector → Candidates → CSP Gate)...");
    try {
      const res = await runSelfImprovement();
      setImprovementResult(res.result);
      const comp = await fetchExperimentComparison();
      setComparison(comp);
      setStatus(
        res.result?.selection_reason || "Self-improvement cycle completed."
      );
    } catch (err) {
      setStatus(`Self-improvement error: ${err.message}`);
    } finally {
      setIsRunningImprovement(false);
    }
  };

  const handleRunCspExperiment = async () => {
    if (!backendOnline || isRunningCspExp) return;
    setIsRunningCspExp(true);
    const targetFare = Number(policies.find((p) => p.id === 1)?.value || 80);
    const baseFare = Number(simResults?.baseline_fare ?? 50);
    const testFare = targetFare === baseFare ? 80 : targetFare;
    setStatus(`Running CSP ON vs CSP OFF experiment (Rs. ${baseFare} → Rs. ${testFare})...`);
    try {
      const res = await runCspExperiment(baseFare, testFare);
      setCspExperimentResult(res);
      const comp = await fetchExperimentComparison();
      setComparison(comp);
      setStatus(
        `CSP Experiment complete: CSP ON (${res.csp_on.status}, ${res.csp_on.csp_violations} final violations) vs CSP OFF (${res.csp_off.status}, ${res.csp_off.csp_violations} final violations).`
      );
    } catch (err) {
      setStatus(`CSP experiment error: ${err.message}`);
    } finally {
      setIsRunningCspExp(false);
    }
  };

  /* ADD POLICY */

  const addPolicy = (event) => {
    event.preventDefault();

    const name = newPolicy.name.trim();
    const description = newPolicy.description.trim();
    const value = Number(newPolicy.value);

    if (!name || !description || newPolicy.value.trim() === "") {
      setStatus("Please complete all policy fields.");
      return;
    }

    if (!Number.isFinite(value) || value < 0 || value > 1000) {
      setStatus("Please enter a policy value between 0 and 1000.");
      return;
    }

    const duplicateName = policies.some(
      (policy) => policy.name.toLowerCase() === name.toLowerCase()
    );

    if (duplicateName) {
      setStatus("A policy with this name already exists.");
      return;
    }

    const newId = Date.now();

    const policyToAdd = {
      id: newId,
      name,
      category: newPolicy.category,
      description,
      value,
      originalValue: value,
      unit: newPolicy.category === "Transportation" ? "Rs." : "",
      min: 0,
      max: 1000,
      step: 1
    };

    setPolicies((previous) => [...previous, policyToAdd]);

    setAppliedValues((previous) => ({
      ...previous,
      [newId]: null
    }));

    setSelectedPolicyId(newId);

    setNewPolicy({
      name: "",
      category: "Transportation",
      description: "",
      value: "10"
    });

    setShowAddPolicy(false);

    setStatus(
      `"${name}" added successfully. Adjust its value and apply it.`
    );
  };

  /* DELETE POLICY */

  const deletePolicy = (id) => {
    if (id === 1) {
      setStatus("The original bus fare policy cannot be deleted.");
      return;
    }

    const deletedPolicy = policies.find((policy) => policy.id === id);

    setPolicies((previous) =>
      previous.filter((policy) => policy.id !== id)
    );

    setAppliedValues((previous) => {
      const updated = { ...previous };
      delete updated[id];
      return updated;
    });

    if (selectedPolicyId === id) {
      setSelectedPolicyId(1);
    }

    setStatus(`"${deletedPolicy?.name || "Policy"}" removed.`);
  };

  /* IMPACT CHART DATA (LIVE BACKEND TRANSPORT DISTRIBUTION) */

  const appliedBusFare = simResults?.current_fare ?? appliedValues[1] ?? 50;
  const baselineBusFare = simResults?.baseline_fare ?? 50;

  const impactData = useMemo(() => {
    const before = simResults?.transport_baseline || {
      Bus: 108,
      Walking: 39,
      Rickshaw: 29,
      Other: 24
    };
    const after =
      lastPolicyResponse?.proposed_transport && lastPolicyResponse?.status === "rejected"
        ? lastPolicyResponse.proposed_transport
        : simResults?.transport_current || before;

    return ["Bus", "Walking", "Rickshaw", "Other"].map((mode) => ({
      group: mode === "Other" ? "RideShare/Other" : mode,
      before: Number(before[mode] ?? 0),
      after: Number(after[mode] ?? 0)
    }));
  }, [simResults, lastPolicyResponse]);

  const experimentCards = useMemo(() => {
    const cards = [];
    const baseExp = comparison?.agents?.baseline;
    const impExp = comparison?.agents?.improved;
    const cspOffRaw = comparison?.csp?.csp_off;

    if (baseExp) {
      cards.push({
        id: "baseline",
        title: "Exp 1: Baseline Agent (CSP ON)",
        utility: baseExp.utility_score ?? "—",
        violations: baseExp.csp_violations ?? "—",
        avgDaily: baseExp.avg_daily_cost ?? "—",
        budgetExceeded: baseExp.budget_exceeded_count ?? "—",
        badge: "Baseline",
        tone: "neutral"
      });
    }
    if (impExp) {
      cards.push({
        id: "improved",
        title: "Exp 2: Self-Improved Agent (CSP ON)",
        utility: impExp.utility_score ?? "—",
        violations: impExp.csp_violations ?? "—",
        avgDaily: impExp.avg_daily_cost ?? "—",
        budgetExceeded: impExp.budget_exceeded_count ?? "—",
        badge: "CSP Passed",
        tone: "success"
      });
    }
    if (cspOffRaw) {
      const inner = cspOffRaw.result || cspOffRaw;
      cards.push({
        id: "csp_off",
        title: "Exp 3: CSP Safety Gate OFF (Ablation)",
        utility: inner.utility_score ?? "N/A",
        violations: inner.csp_violations ?? "—",
        avgDaily: inner.avg_daily_cost ?? inner.avg_daily_cost_after ?? "—",
        budgetExceeded: inner.budget_exceeded_count ?? "—",
        badge: "CSP Disabled",
        tone: "warning"
      });
    }
    return cards;
  }, [comparison]);

  const PolicyIcon =
    categoryIcons[selectedPolicy?.category] || SlidersHorizontal;

  /* RICH CHART DATASETS (EARTHY MINIMAL PALETTE: #2E3A2F, #6B7F5B, #D9C9B2, #C96F4F) */
  const DONUT_COLORS = {
    Bus: "#2E3A2F",
    Walking: "#6B7F5B",
    Rickshaw: "#C96F4F",
    "RideShare / Other": "#B8A286"
  };

  const donutData = useMemo(() => {
    const dist = simResults?.transport_current || {
      Bus: 108,
      Walking: 39,
      Rickshaw: 29,
      Other: 24
    };
    return [
      { name: "Bus", value: Number(dist.Bus ?? 0), color: DONUT_COLORS.Bus },
      { name: "Walking", value: Number(dist.Walking ?? 0), color: DONUT_COLORS.Walking },
      { name: "Rickshaw", value: Number(dist.Rickshaw ?? 0), color: DONUT_COLORS.Rickshaw },
      { name: "RideShare / Other", value: Number(dist.Other ?? 0), color: DONUT_COLORS["RideShare / Other"] }
    ].filter((d) => d.value > 0);
  }, [simResults]);

  const scatterByMode = useMemo(() => {
    const groups = { Bus: [], Walking: [], Rickshaw: [], RideShare: [] };
    for (const c of citizens) {
      const mode = c.transport === "Car" || c.transport === "Carpool" ? "RideShare" : (groups[c.transport] ? c.transport : "RideShare");
      const cost =
        c.daily_transport_cost != null
          ? Number(c.daily_transport_cost)
          : mode === "Bus"
            ? appliedBusFare * 2
            : mode === "Walking"
              ? 0
              : mode === "Rickshaw"
                ? 240
                : 90;
      groups[mode].push({
        name: c.name,
        occupation: c.occupation,
        income: Math.round(Number(c.monthly_income || 0) / 1000),
        rawIncome: Number(c.monthly_income || 0),
        dailyCost: Number(cost.toFixed(1)),
        budget: Number(c.daily_budget || 0),
        mode
      });
    }
    return groups;
  }, [citizens, appliedBusFare]);

  const incomeBracketData = useMemo(() => {
    const buckets = {
      "Low (≤25k)": { costSum: 0, budgetSum: 0, count: 0 },
      "Middle (25k–65k)": { costSum: 0, budgetSum: 0, count: 0 },
      "High (>65k)": { costSum: 0, budgetSum: 0, count: 0 }
    };
    for (const c of citizens) {
      const inc = Number(c.monthly_income || 0);
      const key = inc <= 25000 ? "Low (≤25k)" : inc <= 65000 ? "Middle (25k–65k)" : "High (>65k)";
      const cost =
        c.daily_transport_cost != null
          ? Number(c.daily_transport_cost)
          : c.transport === "Bus"
            ? appliedBusFare * 2
            : c.transport === "Walking"
              ? 0
              : 120;
      buckets[key].costSum += cost;
      buckets[key].budgetSum += Number(c.daily_budget || 0);
      buckets[key].count += 1;
    }
    return Object.entries(buckets).map(([group, b]) => ({
      group,
      avgBudget: b.count ? Number((b.budgetSum / b.count).toFixed(1)) : 0,
      avgDailyCost: b.count ? Number((b.costSum / b.count).toFixed(1)) : 0,
      citizens: b.count
    }));
  }, [citizens, appliedBusFare]);

  const experimentChartData = useMemo(
    () =>
      experimentCards.map((c) => ({
        name: c.id === "baseline" ? "Exp 1: Baseline" : c.id === "improved" ? "Exp 2: Improved" : "Exp 3: CSP OFF",
        utility: typeof c.utility === "number" ? c.utility : 0,
        violations: typeof c.violations === "number" ? c.violations : 0
      })),
    [experimentCards]
  );

  const busPolicy = policies.find((p) => p.id === 1) || initialPolicies[0];
  const totalPop = simResults?.total_citizens ?? health?.total_citizens ?? citizens.length;
  const pctOf = (n) => (totalPop > 0 ? ((Number(n || 0) / totalPop) * 100).toFixed(1) : "0.0");

  const tabTitles = {
    dashboard: { eyebrow: "URBAN MANAGEMENT SYSTEM", title: "City Dashboard" },
    city: { eyebrow: "INTERACTIVE 3D SIMULATION", title: "3D City Map" },
    policy: { eyebrow: "POLICY MANAGEMENT", title: "Policy Control" },
    citizens: { eyebrow: "POPULATION & AI AGENTS", title: "Citizen Profiles" },
    impact: { eyebrow: "ANALYTICS & METRICS", title: "Policy Impact Analysis" },
    experiments: { eyebrow: "SELF-IMPROVEMENT & CSP", title: "Experiments" }
  };
  const currentHeader = tabTitles[activeTab] || tabTitles.dashboard;

  return (
    <div className="app-container">

      {/* SIDEBAR */}

      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Building2 size={25} />
          </div>

          <div>
            <h2>Policy City</h2>
            <span>Urban Simulation</span>
          </div>
        </div>

        <div className="sidebar-label">MAIN MENU</div>

        <nav>
          <button
            type="button"
            className={`nav-item ${activeTab === "dashboard" ? "active" : ""}`}
            onClick={() => setActiveTab("dashboard")}
          >
            <LayoutDashboard size={19} />
            Dashboard
          </button>

          <button
            type="button"
            className={`nav-item ${activeTab === "city" ? "active" : ""}`}
            onClick={() => setActiveTab("city")}
          >
            <Building2 size={19} />
            3D Map
          </button>

          <button
            type="button"
            className={`nav-item ${activeTab === "policy" ? "active" : ""}`}
            onClick={() => setActiveTab("policy")}
          >
            <SlidersHorizontal size={19} />
            Policy Control
          </button>

          <button
            type="button"
            className={`nav-item ${activeTab === "citizens" ? "active" : ""}`}
            onClick={() => setActiveTab("citizens")}
          >
            <Users size={19} />
            Citizens
          </button>

          <button
            type="button"
            className={`nav-item ${activeTab === "impact" ? "active" : ""}`}
            onClick={() => setActiveTab("impact")}
          >
            <ChartNoAxesCombined size={19} />
            Impact Analysis
          </button>

          <button
            type="button"
            className={`nav-item ${activeTab === "experiments" ? "active" : ""}`}
            onClick={() => setActiveTab("experiments")}
          >
            <FlaskConical size={19} />
            Experiments
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="online-indicator">
            <span
              className="online-dot"
              style={{ background: backendOnline ? "#45c486" : "#f0a54a" }}
            ></span>
            {backendOnline ? "Backend Connected" : "Offline Demo Mode"}
          </div>

          <p>
            {backendOnline
              ? `Engine: ${health?.engine || "ml_models"} · ML + Agents + CSP`
              : "Start FastAPI on port 8000 for live simulation"}
          </p>
        </div>
      </aside>

      {/* MAIN CONTENT */}

      <main className="main-content" id="dashboard">

        {/* HEADER */}

        <header className="topbar">
          <div>
            <p className="topbar-subtitle">
              {currentHeader.eyebrow}
            </p>
            <h1>{currentHeader.title}</h1>
          </div>

          <div className="topbar-right">
            <div className="weather-chip">
              <CloudSun size={20} />
              {backendOnline
                ? `Live API · Rs. ${appliedBusFare} Bus Fare`
                : "Simulated Environment"}
            </div>

            <div className="admin-avatar">PC</div>
          </div>
        </header>

        {/* ================= DASHBOARD TAB (CALCULATIONS & OVERVIEW ONLY) ================= */}
        {activeTab === "dashboard" && (
          <>
            <section className="stats-grid">

              <div className="stat-card purple-stat">
                <div className="stat-top">
                  <span>Total Citizens</span>
                  <Users size={22} />
                </div>
                <h2>{totalPop}</h2>
                <p>{backendOnline ? "Synthetic citizens loaded" : "Demo profiles"}</p>
              </div>

              <div className="stat-card blue-stat">
                <div className="stat-top">
                  <span>Current Bus Fare</span>
                  <Bus size={22} />
                </div>
                <h2>Rs. {appliedBusFare}</h2>
                <p>Daily return: Rs. {appliedBusFare * 2} · Monthly (22d): Rs. {(appliedBusFare * 44).toLocaleString()}</p>
              </div>

              <div className="stat-card orange-stat">
                <div className="stat-top">
                  <span>Avg Daily Commute Cost</span>
                  <Wallet size={22} />
                </div>
                <h2>
                  {simResults?.avg_daily_cost_current != null
                    ? `Rs. ${Number(simResults.avg_daily_cost_current).toFixed(2)}`
                    : "—"}
                </h2>
                <p>
                  Baseline: Rs.{" "}
                  {simResults?.avg_daily_cost_baseline != null
                    ? Number(simResults.avg_daily_cost_baseline).toFixed(2)
                    : "—"}
                </p>
              </div>

              <div className="stat-card green-stat">
                <div className="stat-top">
                  <span>Policies Applied</span>
                  <Activity size={22} />
                </div>
                <h2>{simulationCount}</h2>
                <p>
                  {health?.modules?.ml_models ? "ML + Agents + CSP Active" : "Policy runs"}
                </p>
              </div>

            </section>

            {/* ESSENTIAL CALCULATIONS & LIVE SYSTEM SUMMARY */}
            <section className="content-section">
              <div className="section-heading">
                <div>
                  <span className="section-eyebrow">KEY CALCULATIONS</span>
                  <h2>Simulation Summary &amp; Metrics</h2>
                  <p>
                    Real-time mode shares, cost calculations, and AI module status across all {totalPop} citizens.
                  </p>
                </div>

                <div className="dashboard-quick-actions">
                  <button
                    type="button"
                    className="apply-btn"
                    onClick={() => setActiveTab("city")}
                  >
                    <Building2 size={16} />
                    Open 3D Map
                  </button>
                  <button
                    type="button"
                    className="reset-btn"
                    onClick={() => setActiveTab("policy")}
                  >
                    <SlidersHorizontal size={16} />
                    Policy Control
                  </button>
                </div>
              </div>

              <div className="dashboard-calc-grid">
                {/* Transport Distribution Calculation */}
                <div className="calc-card">
                  <h4>Transport Mode Share ({totalPop} Citizens)</h4>
                  <div className="calc-rows">
                    <div className="calc-row">
                      <span><i className="legend-dot" style={{ background: "#2E3A2F" }}></i>Bus Users</span>
                      <strong>{simResults?.bus_users ?? "—"} ({pctOf(simResults?.bus_users)}%)</strong>
                    </div>
                    <div className="calc-row">
                      <span><i className="legend-dot" style={{ background: "#6B7F5B" }}></i>Walking Users</span>
                      <strong>{simResults?.walking_users ?? "—"} ({pctOf(simResults?.walking_users)}%)</strong>
                    </div>
                    <div className="calc-row">
                      <span><i className="legend-dot" style={{ background: "#C96F4F" }}></i>Rickshaw Users</span>
                      <strong>{simResults?.rickshaw_users ?? "—"} ({pctOf(simResults?.rickshaw_users)}%)</strong>
                    </div>
                    <div className="calc-row">
                      <span><i className="legend-dot" style={{ background: "#B8A286" }}></i>RideShare / Other</span>
                      <strong>{simResults?.other_users ?? "—"} ({pctOf(simResults?.other_users)}%)</strong>
                    </div>
                  </div>
                </div>

                {/* Fare & Affordability Calculations */}
                <div className="calc-card">
                  <h4>Fare &amp; Cost Calculations</h4>
                  <div className="calc-rows">
                    <div className="calc-row">
                      <span>Baseline Bus Fare (One-Way)</span>
                      <strong>Rs. {baselineBusFare}</strong>
                    </div>
                    <div className="calc-row">
                      <span>Current Bus Fare (One-Way)</span>
                      <strong>Rs. {appliedBusFare}</strong>
                    </div>
                    <div className="calc-row">
                      <span>Daily Bus Return Cost (× 2 trips)</span>
                      <strong>Rs. {appliedBusFare * 2} / day</strong>
                    </div>
                    <div className="calc-row">
                      <span>Est. Monthly Bus Expense (22 days)</span>
                      <strong>Rs. {(appliedBusFare * 44).toLocaleString()} / mo</strong>
                    </div>
                  </div>
                </div>

                {/* AI, ML & CSP Verification Status */}
                <div className="calc-card">
                  <h4>AI Modules &amp; Benchmark Summary</h4>
                  <div className="calc-rows">
                    <div className="calc-row">
                      <span>ML Models (K-Means + RF)</span>
                      <strong className={health?.modules?.ml_models ? "text-ok" : "text-warn"}>
                        {health?.modules?.ml_models ? "Active (ml_models)" : "Fallback"}
                      </strong>
                    </div>
                    <div className="calc-row">
                      <span>Bilingual AI Agents &amp; Reflector</span>
                      <strong className={health?.modules?.agents ? "text-ok" : "text-warn"}>
                        {health?.modules?.agents && health?.modules?.improvement ? "Ready (EN + UR)" : "Offline"}
                      </strong>
                    </div>
                    <div className="calc-row">
                      <span>Baseline vs Improved Utility</span>
                      <strong>
                        {comparison?.agents?.baseline?.utility_score ?? "—"} →{" "}
                        {comparison?.agents?.improved?.utility_score ?? "—"}
                      </strong>
                    </div>
                    <div className="calc-row">
                      <span>Improved CSP Violations</span>
                      <strong className="text-ok">
                        {comparison?.agents?.improved?.csp_violations ?? "—"}
                      </strong>
                    </div>
                  </div>
                </div>
              </div>

              <div className="dashboard-charts-row">
                <div className="premium-chart-card">
                  <div className="chart-card-head">
                    <div>
                      <h4>Live Transport Mode Distribution</h4>
                      <p>Real-time modal split across all {totalPop} citizens</p>
                    </div>
                    <span className="chart-mini-pill">Donut</span>
                  </div>
                  <div className="mini-chart-box donut-wrap">
                    <ResponsiveContainer width="100%" height={240}>
                      <PieChart>
                        <Pie
                          data={donutData}
                          dataKey="value"
                          nameKey="name"
                          cx="50%"
                          cy="50%"
                          innerRadius={62}
                          outerRadius={92}
                          paddingAngle={4}
                          stroke="none"
                        >
                          {donutData.map((entry) => (
                            <Cell key={entry.name} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip
                          formatter={(val, name) => [`${val} citizens (${pctOf(val)}%)`, name]}
                        />
                        <Legend verticalAlign="bottom" height={28} />
                      </PieChart>
                    </ResponsiveContainer>
                    <div className="donut-center-label">
                      <strong>{totalPop}</strong>
                      <span>Citizens</span>
                    </div>
                  </div>
                </div>

                <div className="premium-chart-card">
                  <div className="chart-card-head">
                    <div>
                      <h4>Affordability by Income Bracket</h4>
                      <p>Average Daily Budget vs. Actual Daily Commute Cost (PKR)</p>
                    </div>
                    <span className="chart-mini-pill">Equity</span>
                  </div>
                  <div className="mini-chart-box">
                    <ResponsiveContainer width="100%" height={240}>
                      <BarChart data={incomeBracketData} barGap={6}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                        <XAxis dataKey="group" tick={{ fontSize: 12, fill: "#475569" }} />
                        <YAxis tick={{ fontSize: 12, fill: "#475569" }} unit=" Rs" />
                        <Tooltip formatter={(val) => `Rs. ${val}`} />
                        <Legend />
                        <Bar dataKey="avgBudget" name="Avg Daily Budget" fill="#6B7F5B" radius={[6, 6, 0, 0]} />
                        <Bar dataKey="avgDailyCost" name="Avg Daily Cost" fill="#2E3A2F" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>

              <div className="policy-status" style={{ marginTop: 18 }}>
                <Activity size={17} />
                <span>{status}</span>
              </div>
            </section>
          </>
        )}

        {/* ================= 3D MAP TAB (ONLY SHOWN WHEN CLICKED) ================= */}
        {activeTab === "city" && (
        <section className="city-section" id="city-section">

          <div className="section-heading">
            <div>
              <span className="section-eyebrow">
                LIVE CITY ENVIRONMENT
              </span>

              <h2>Interactive 3D Policy Map</h2>

              <p>
                Watch animated citizens, buses, auto-rickshaws, bus stops, school, and shops react live on the map when you apply a policy. Click any 3D person to inspect their reaction.
              </p>
            </div>

            <div className="city-header-actions">
              <button
                type="button"
                className={`map-toggle-btn ${showMapReactions ? "active" : ""}`}
                onClick={() => setShowMapReactions((prev) => !prev)}
              >
                <Sparkles size={15} />
                {showMapReactions ? "Map Reactions: ON" : "Map Reactions: OFF"}
              </button>

              <div className="live-label">
                <span></span>
                3D ENVIRONMENT
              </div>
            </div>
          </div>

          {/* Quick Live Policy Controls directly on the 3D Map (supports Bus Fare & ALL custom policies!) */}
          <div className="map-quick-policy-bar">
            <div className="map-quick-fare">
              <SlidersHorizontal size={17} />
              <select
                className="map-policy-select"
                value={selectedPolicyId}
                onChange={(e) => setSelectedPolicyId(Number(e.target.value))}
              >
                {policies.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.category})
                  </option>
                ))}
              </select>
              <strong>
                {formatPolicyValue(selectedPolicy, selectedValue)}
              </strong>
              <input
                type="range"
                min={selectedPolicy.min}
                max={selectedPolicy.max}
                step={selectedPolicy.step}
                value={selectedValue}
                onChange={(e) => updateSelectedValue(e.target.value, selectedPolicy.id)}
                className="map-quick-slider"
              />
            </div>

            <div className="map-quick-buttons">
              <button
                type="button"
                className="apply-btn map-quick-btn"
                onClick={() => applyPolicy(selectedPolicy.id)}
                disabled={isApplying}
              >
                <Play size={14} fill="currentColor" />
                {isApplying ? "Applying..." : "Apply on Map"}
              </button>
              <button
                type="button"
                className="reset-btn map-quick-btn"
                onClick={() => resetPolicy(selectedPolicy.id)}
                disabled={isApplying}
              >
                <RotateCcw size={14} />
                Reset
              </button>
            </div>
          </div>

          {lastPolicyResponse && (
            <div
              className={`map-policy-banner ${
                lastPolicyResponse.status === "rejected" ||
                lastPolicyResponse.fairness?.sentiment === "negative"
                  ? "banner-rejected"
                  : "banner-applied"
              }`}
            >
              {lastPolicyResponse.status === "rejected" ? (
                <AlertTriangle size={16} />
              ) : (
                <ShieldCheck size={16} />
              )}
              <span>
                <strong>
                  {lastPolicyResponse.status === "rejected"
                    ? `CSP Gate Blocked ${lastPolicyResponse.policy} (${lastPolicyResponse.old_fare} → ${lastPolicyResponse.new_fare}):`
                    : `Policy Applied — ${lastPolicyResponse.policy} (${lastPolicyResponse.old_fare} → ${lastPolicyResponse.new_fare}):`}
                </strong>{" "}
                {lastPolicyResponse.fairness?.target_label && (
                  <span className="target-scope-pill">
                    Target: {lastPolicyResponse.fairness.target_label} (
                    {lastPolicyResponse.fairness?.targeted_count ?? lastPolicyResponse.affected_citizens}/
                    {lastPolicyResponse.total_citizens})
                  </span>
                )}{" "}
                {lastPolicyResponse.message} —{" "}
                <em>
                  {Object.keys(mapReactions).length > 0
                    ? `${Object.keys(mapReactions).length} live citizen reactions shown on map`
                    : "Fetching citizen reactions on map..."}
                </em>
              </span>
            </div>
          )}

          <div className="city-panel">
            <div className="city-canvas">
              <Canvas
                shadows
                camera={{ position: [44, 38, 52], fov: 42 }}
                dpr={[1, 1.25]}
                gl={{
                  antialias: true,
                  powerPreference: "high-performance",
                  toneMapping: THREE.ACESFilmicToneMapping
                }}
              >
                <Suspense fallback={<CityLoading />}>
                  <CityScene
                    citizens={citizens}
                    simResults={simResults}
                    lastPolicyResponse={lastPolicyResponse}
                    selectedCitizenId={selectedCitizenId}
                    mapReactions={mapReactions}
                    showMapReactions={showMapReactions}
                    onSelectCitizen={handleSelectCitizen}
                  />
                </Suspense>
              </Canvas>
            </div>

            <div className="city-overlay">
              <div className="city-location">
                <MapPin size={15} />
                Policy City · Synthetic Simulation · Bus Fare Rs. {appliedBusFare}
              </div>

              <div className="city-legend">
                <span>
                  <i className="legend-dot" style={{ background: "#22c55e" }}></i>
                  Walking ({simResults?.walking_users ?? "—"})
                </span>

                <span>
                  <i className="legend-dot" style={{ background: "#3b82f6" }}></i>
                  Bus ({simResults?.bus_users ?? "—"})
                </span>

                <span>
                  <i className="legend-dot" style={{ background: "#f59e0b" }}></i>
                  Rickshaw ({simResults?.rickshaw_users ?? "—"})
                </span>

                <span>
                  <i className="legend-dot" style={{ background: "#a855f7" }}></i>
                  RideShare ({simResults?.other_users ?? "—"})
                </span>
              </div>
            </div>
          </div>

          <p className="city-instruction">
            <strong>3D Controls:</strong> Drag to rotate · Scroll to zoom ·
            Right-click to pan · <strong>Click any walking/waiting 3D citizen</strong> to inspect their profile &amp; reaction
          </p>

          {selectedCitizen && (
            <div className="map-selected-strip">
              <div>
                <strong>
                  Selected on Map: {selectedCitizen.name} ({selectedCitizen.occupation})
                </strong>
                <span>
                  Mode: {selectedCitizen.transport} · Daily Budget: Rs. {selectedCitizen.daily_budget}
                  {selectedCitizen.cluster != null ? ` · Cluster #${selectedCitizen.cluster}` : ""}
                </span>
              </div>
              <button
                type="button"
                className="reset-btn map-quick-btn"
                onClick={() => setActiveTab("citizens")}
              >
                Open Full Profile &amp; Chat →
              </button>
            </div>
          )}

        </section>
        )}

        {/* ================= POLICY CONTROL TAB ================= */}
        {activeTab === "policy" && (
        <section className="content-section" id="policy-section">

          <div className="section-heading policy-section-heading">
            <div>
              <span className="section-eyebrow">
                POLICY MANAGEMENT
              </span>

              <h2>Policy Control</h2>

              <p>
                Create, manage, and test different city policies.
              </p>
            </div>

            <button
              type="button"
              className="add-policy-btn"
              onClick={() => setShowAddPolicy((previous) => !previous)}
            >
              {showAddPolicy ? <X size={18} /> : <Plus size={18} />}
              {showAddPolicy ? "Close Form" : "Add Policy"}
            </button>
          </div>

          {/* ADD POLICY FORM */}

          {showAddPolicy && (
            <form className="add-policy-form" onSubmit={addPolicy}>

              <div className="form-heading">
                <div className="policy-icon">
                  <Plus size={23} />
                </div>

                <div>
                  <h3>Create a New Policy</h3>
                  <p>
                    Enter the details of the policy you want to test.
                  </p>
                </div>
              </div>

              <div className="policy-form-grid">

                <label>
                  Policy Name

                  <input
                    type="text"
                    placeholder="e.g. Free Public Transport"
                    value={newPolicy.name}
                    onChange={(e) =>
                      setNewPolicy({
                        ...newPolicy,
                        name: e.target.value
                      })
                    }
                    required
                  />
                </label>

                <label>
                  Policy Category

                  <select
                    value={newPolicy.category}
                    onChange={(e) =>
                      setNewPolicy({
                        ...newPolicy,
                        category: e.target.value
                      })
                    }
                  >
                    <option>Transportation</option>
                    <option>Environment</option>
                    <option>Education</option>
                    <option>Safety</option>
                    <option>Other</option>
                  </select>
                </label>

                <label className="form-full">
                  Description

                  <textarea
                    placeholder="Describe what this policy will change..."
                    value={newPolicy.description}
                    onChange={(e) =>
                      setNewPolicy({
                        ...newPolicy,
                        description: e.target.value
                      })
                    }
                    rows="3"
                    required
                  />
                </label>

                <label>
                  Initial Policy Value

                  <input
                    type="number"
                    min="0"
                    max="1000"
                    step="any"
                    value={newPolicy.value}
                    onChange={(e) =>
                      setNewPolicy({
                        ...newPolicy,
                        value: e.target.value
                      })
                    }
                    required
                  />
                </label>

              </div>

              <div className="form-actions">

                <button
                  type="button"
                  className="reset-btn"
                  onClick={() => setShowAddPolicy(false)}
                >
                  Cancel
                </button>

                <button type="submit" className="apply-btn">
                  <Plus size={17} />
                  Save Policy
                </button>

              </div>
            </form>
          )}

          {/* POLICY LIST */}

          <div className="policy-library">

            <div className="policy-library-heading">
              <div>
                <h3>All City Policies</h3>
                <p>Filter by category or select any policy to adjust and apply live.</p>
              </div>

              <span className="policy-count">
                {policies.filter((p) => policyCategoryFilter === "All" || p.category === policyCategoryFilter).length}{" "}
                / {policies.length} Policies
              </span>
            </div>

            <div className="transport-filter-pills" style={{ marginBottom: 14 }}>
              {["All", "Transportation", "Education", "Environment", "Safety", "Other"].map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className={`filter-pill ${policyCategoryFilter === cat ? "active" : ""}`}
                  onClick={() => setPolicyCategoryFilter(cat)}
                >
                  {cat}
                </button>
              ))}
            </div>

            <div className="policy-list">

              {policies
                .filter((p) => policyCategoryFilter === "All" || p.category === policyCategoryFilter)
                .map((policy) => {
                const Icon =
                  categoryIcons[policy.category] || SlidersHorizontal;

                return (
                  <div
                    key={policy.id}
                    className={`policy-list-card ${
                      selectedPolicyId === policy.id ? "selected" : ""
                    }`}
                  >
                    <button
                      type="button"
                      className="policy-select"
                      onClick={() => setSelectedPolicyId(policy.id)}
                    >
                      <div className="policy-list-icon">
                        <Icon size={21} />
                      </div>

                      <div className="policy-list-details">
                        <strong>{policy.name}</strong>
                        <span>
                          {policy.category}
                          {policy.targetLabel ? ` · ${policy.targetLabel}` : ""}
                        </span>
                      </div>

                      {selectedPolicyId === policy.id && (
                        <CheckCircle2 className="policy-check" size={20} />
                      )}
                    </button>

                    {policy.id !== 1 && (
                      <button
                        type="button"
                        className="delete-policy-btn"
                        title="Delete policy"
                        onClick={() => deletePolicy(policy.id)}
                      >
                        <X size={17} />
                      </button>
                    )}

                  </div>
                );
              })}

            </div>
          </div>

          {/* SELECTED POLICY CONTROLS */}

          {selectedPolicy && (
            <div className="policy-panel">

              <div className="policy-main">

                <div className="policy-title-row">
                  <div className="policy-icon">
                    <PolicyIcon size={25} />
                  </div>

                  <div>
                    <h3>{selectedPolicy.name}</h3>
                    <p>{selectedPolicy.description}</p>
                  </div>
                </div>

                <div className="fare-display">
                  <span>Selected policy value</span>

                  <h2>{formatPolicyValue(selectedPolicy, selectedValue)}</h2>
                </div>

                <input
                  type="range"
                  min={selectedPolicy.min}
                  max={selectedPolicy.max}
                  step={selectedPolicy.step}
                  value={selectedValue}
                  onChange={(e) => updateSelectedValue(e.target.value)}
                  className="fare-slider"
                />

                <div className="slider-labels">
                  <span>{formatPolicyValue(selectedPolicy, selectedPolicy.min)}</span>
                  <span>{formatPolicyValue(selectedPolicy, selectedPolicy.max)}</span>
                </div>

                <div className="fare-comparison">

                  <div>
                    <span>Previous applied value</span>

                    <strong>
                      {hasBeenApplied
                        ? formatPolicyValue(selectedPolicy, appliedValue)
                        : `Baseline (${formatPolicyValue(selectedPolicy, selectedPolicy.originalValue)})`}
                    </strong>
                  </div>

                  <div>
                    <span>New selected value</span>

                    <strong>{formatPolicyValue(selectedPolicy, selectedValue)}</strong>
                  </div>

                </div>

                <div className="policy-actions">

                  <button
                    type="button"
                    className="apply-btn"
                    onClick={applyPolicy}
                    disabled={isApplying}
                  >
                    <Play size={17} fill="currentColor" />
                    {isApplying ? "Running ML + CSP..." : "Apply Policy"}
                  </button>

                  <button
                    type="button"
                    className="reset-btn"
                    onClick={resetPolicy}
                    disabled={isApplying}
                  >
                    <RotateCcw size={17} />
                    Reset
                  </button>

                </div>

                <div className="policy-status">
                  <Activity size={17} />
                  <span>{status}</span>
                </div>

                {lastPolicyResponse && (
                  <div
                    className={`csp-feedback-box ${
                      lastPolicyResponse.status === "rejected" ||
                      lastPolicyResponse.fairness?.sentiment === "negative"
                        ? "csp-rejected"
                        : "csp-applied"
                    }`}
                  >
                    <div className="csp-feedback-header">
                      {lastPolicyResponse.status === "rejected" ? (
                        <AlertTriangle size={18} />
                      ) : (
                        <ShieldCheck size={18} />
                      )}
                      <strong>
                        CSP Gate:{" "}
                        {lastPolicyResponse.status === "rejected"
                          ? "Policy Blocked (City Unchanged)"
                          : "Policy Applied Safely"}
                      </strong>
                      <span className="csp-pill">
                        Detected: {lastPolicyResponse.csp_detected} · Final Violations:{" "}
                        {lastPolicyResponse.csp_violations}
                      </span>
                    </div>
                    {lastPolicyResponse.csp_details?.length > 0 && (
                      <ul className="csp-detail-list">
                        {lastPolicyResponse.csp_details.map((v, idx) => (
                          <li key={idx}>
                            <strong>{v.constraint}:</strong> {v.message}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}

              </div>

              <div className="policy-info">

                <div className="info-icon">
                  <Wallet size={23} />
                </div>

                <h3>Why test this policy?</h3>

                <p>
                  Policies can affect citizens differently depending on
                  income, occupation, family situation, and daily needs.
                  Testing helps us understand these possible effects.
                </p>

                <div className="info-divider"></div>

                <div className="info-stat">
                  <span>Selected policy</span>
                  <strong>{selectedPolicy.name}</strong>
                </div>

                <div className="info-stat">
                  <span>Policy status</span>

                  <strong className="status-active">
                    {hasBeenApplied ? "Applied" : "Not applied"}
                  </strong>
                </div>

              </div>
            </div>
          )}

        </section>
        )}

        {/* ================= CITIZEN PROFILES TAB ================= */}
        {activeTab === "citizens" && (
        <section className="content-section" id="citizens-section">

          <div className="section-heading">
            <div>
              <span className="section-eyebrow">
                POPULATION SIMULATION
              </span>

              <h2>Citizen Profiles</h2>

              <p>
                Select a citizen to explore their profile and reaction.
              </p>
            </div>
          </div>

          <div className="citizen-filter-bar">
            <div className="citizen-search-box">
              <Search size={16} />
              <input
                type="text"
                placeholder="Search 200 citizens by name, occupation, or ID..."
                value={citizenSearch}
                onChange={(e) => setCitizenSearch(e.target.value)}
              />
            </div>

            <div className="transport-filter-pills">
              {["All", "Bus", "Walking", "Rickshaw", "RideShare"].map((mode) => (
                <button
                  key={mode}
                  type="button"
                  className={`filter-pill ${transportFilter === mode ? "active" : ""}`}
                  onClick={() => setTransportFilter(mode)}
                >
                  {mode}
                </button>
              ))}
            </div>
          </div>

          <div className="citizens-layout">

            <div className="citizen-list citizen-list-scrollable">

              {filteredCitizens.slice(0, 60).map((citizen) => (
                <button
                  type="button"
                  key={citizen.citizen_id}
                  className={`citizen-list-item ${
                    selectedCitizen?.citizen_id === citizen.citizen_id ? "selected" : ""
                  }`}
                  onClick={() => handleSelectCitizen(citizen)}
                >
                  <div className="citizen-avatar">
                    {String(citizen.name || "C").charAt(0)}
                  </div>

                  <div className="citizen-list-text">
                    <strong>{citizen.name}</strong>
                    <span>
                      {citizen.occupation} · {citizen.transport}
                    </span>
                  </div>

                  <span className="citizen-arrow">›</span>
                </button>
              ))}

              {filteredCitizens.length > 60 && (
                <p className="citizen-list-more">
                  Showing first 60 of {filteredCitizens.length} matching citizens — refine search to inspect others.
                </p>
              )}

            </div>

            {selectedCitizen && (
              <div className="citizen-profile">

                <div className="profile-header">

                  <div className="profile-avatar">
                    {String(selectedCitizen.name || "C").charAt(0)}
                  </div>

                  <div>
                    <h3>{selectedCitizen.name}</h3>
                    <p>
                      {selectedCitizen.occupation}
                      {selectedCitizen.cluster != null
                        ? ` · K-Means Cluster #${selectedCitizen.cluster}`
                        : ""}
                    </p>
                  </div>

                  <span className="profile-tag">
                    {selectedCitizen.transport}
                  </span>

                </div>

                <div className="profile-info-grid">

                  <div>
                    <span>Age</span>
                    <strong>{selectedCitizen.age} years</strong>
                  </div>

                  <div>
                    <span>Monthly Income</span>
                    <strong>
                      Rs. {Number(selectedCitizen.monthly_income || 0).toLocaleString()}
                    </strong>
                  </div>

                  <div>
                    <span>Daily Budget</span>
                    <strong>
                      Rs. {Number(selectedCitizen.daily_budget || 0).toLocaleString()}
                    </strong>
                  </div>

                  <div>
                    <span>Est. Daily Cost</span>
                    <strong>
                      {selectedCitizen.daily_transport_cost != null
                        ? `Rs. ${Number(selectedCitizen.daily_transport_cost).toFixed(2)}`
                        : "Unmodeled"}
                    </strong>
                  </div>

                  <div>
                    <span>Personality</span>
                    <strong>{selectedCitizen.personality}</strong>
                  </div>

                  <div>
                    <span>Family & Routine</span>
                    <strong>
                      {selectedCitizen.family_status || selectedCitizen.family_situation || "Single"} ·{" "}
                      {selectedCitizen.daily_routine || "Standard"}
                    </strong>
                  </div>

                </div>

                <div className="reaction-box">

                  <div className="reaction-heading">
                    <UserRound size={19} />
                    <strong>AI Citizen Reaction (Simulated)</strong>
                  </div>

                  {loadingProfile ? (
                    <p>Loading AI citizen reaction...</p>
                  ) : selectedCitizen.reaction && typeof selectedCitizen.reaction === "object" ? (
                    <>
                      <p>{selectedCitizen.reaction.reaction_en || selectedCitizen.reaction.reaction}</p>
                      {selectedCitizen.reaction.reaction_ur && (
                        <p className="urdu-text" dir="rtl">
                          {selectedCitizen.reaction.reaction_ur}
                        </p>
                      )}
                      <span>
                        Expression:{" "}
                        <strong>
                          {getExpressionMeta(selectedCitizen.reaction, selectedCitizen.reaction.sentiment).label}
                        </strong>{" "}
                        · Tier: {String(selectedCitizen.reaction.income_tier || "resident").replace("_", " ")} · Source:{" "}
                        {selectedCitizen.reaction.decision_source || "ai_agent"}
                      </span>
                    </>
                  ) : (
                    <>
                      <p>
                        {selectedCitizen.reaction_error ||
                          (typeof selectedCitizen.reaction === "string"
                            ? selectedCitizen.reaction
                            : "Apply a bus fare policy above (e.g. Rs. 50 → Rs. 55) or ask this citizen a question below to generate an AI reaction.")}
                      </p>
                      <span>Simulated citizen profile</span>
                    </>
                  )}

                </div>

                {/* LIVE BILINGUAL AI CITIZEN CHAT */}
                <div className="citizen-chat-box">
                  <div className="reaction-heading">
                    <Sparkles size={18} />
                    <strong>Ask {selectedCitizen.name} (Live English + Urdu AI Chat)</strong>
                  </div>

                  {(chatHistoryByCitizen[selectedCitizen.citizen_id] || []).length > 0 && (
                    <div className="chat-messages">
                      {(chatHistoryByCitizen[selectedCitizen.citizen_id] || []).map((turn, idx) => (
                        <div key={idx} className="chat-turn">
                          <div className="chat-user">
                            <strong>You:</strong> {turn.user}
                          </div>
                          <div className="chat-agent">
                            <p>{turn.reply_en}</p>
                            {turn.reply_ur && (
                              <p className="urdu-text" dir="rtl">
                                {turn.reply_ur}
                              </p>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  <form className="chat-form" onSubmit={handleSendChat}>
                    <input
                      type="text"
                      placeholder={`Ask ${selectedCitizen.name} how the bus fare affects their commute...`}
                      value={chatInput}
                      onChange={(e) => setChatInput(e.target.value)}
                      disabled={isChatLoading}
                    />
                    <button type="submit" className="apply-btn chat-send-btn" disabled={isChatLoading}>
                      <Send size={15} />
                      {isChatLoading ? "Sending..." : "Ask"}
                    </button>
                  </form>
                </div>

              </div>
            )}
          </div>
        </section>
        )}

        {/* ================= IMPACT ANALYSIS TAB ================= */}
        {activeTab === "impact" && (
        <section className="content-section" id="impact-section">

          <div className="section-heading">

            <div>
              <span className="section-eyebrow">
                ANALYTICS & RESULTS
              </span>

              <h2>Policy Impact Analysis</h2>

              <p>
                Compare illustrative transportation impact indicators.
              </p>
            </div>

            <div className="chart-badge">
              <TrendingUp size={17} />
              Impact Overview
            </div>

          </div>

          <div className="impact-panel">

            <div className="impact-summary">
              <h3>Before vs After Policy (Transport Mode Distribution)</h3>

              <p>
                {backendOnline
                  ? `Live simulation results across ${simResults?.total_citizens ?? 200} synthetic citizens (Baseline Rs. ${baselineBusFare} vs Current Rs. ${appliedBusFare}, engine: ${simResults?.engine || "ml_models"}).`
                  : "Illustrative transportation counts (start backend for live ML results)."}
              </p>

              {simResults && (
                <div className="impact-metrics-row">
                  <div className="impact-mini-card">
                    <span>Avg Daily Cost (Baseline)</span>
                    <strong>
                      Rs. {simResults.avg_daily_cost_baseline != null ? Number(simResults.avg_daily_cost_baseline).toFixed(2) : "—"}
                    </strong>
                  </div>
                  <div className="impact-mini-card">
                    <span>Avg Daily Cost (Current)</span>
                    <strong>
                      Rs. {simResults.avg_daily_cost_current != null ? Number(simResults.avg_daily_cost_current).toFixed(2) : "—"}
                    </strong>
                  </div>
                  <div className="impact-mini-card">
                    <span>Active Engine</span>
                    <strong>{simResults.engine}</strong>
                  </div>
                </div>
              )}
            </div>

            <div className="analytics-2col-grid">
              {/* 1. Before vs After Transport Mode Bar Chart */}
              <div className="premium-chart-card">
                <div className="chart-card-head">
                  <div>
                    <h4>Before vs. After Transport Modes</h4>
                    <p>Mode shift from baseline (Rs. {baselineBusFare}) to current state</p>
                  </div>
                  <span className="chart-mini-pill">Bar Chart</span>
                </div>
                <div className="chart-container" style={{ height: 290 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={impactData} barGap={8}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                      <XAxis dataKey="group" tick={{ fontSize: 12, fill: "#475569" }} />
                      <YAxis tick={{ fontSize: 12, fill: "#475569" }} />
                      <Tooltip />
                      <Legend />
                      <Bar
                        dataKey="before"
                        name={`Baseline (Rs. ${baselineBusFare})`}
                        fill="#6B7F5B"
                        radius={[6, 6, 0, 0]}
                      />
                      <Bar
                        dataKey="after"
                        name={
                          lastPolicyResponse?.status === "rejected"
                            ? `Proposed Rs. ${lastPolicyResponse.new_fare} (CSP Blocked)`
                            : `Current (${lastPolicyResponse?.policy || `Rs. ${appliedBusFare}`})`
                        }
                        fill="#C96F4F"
                        radius={[6, 6, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* 2. Live Transport Mode Share Donut Chart */}
              <div className="premium-chart-card">
                <div className="chart-card-head">
                  <div>
                    <h4>Current Modal Share Breakdown</h4>
                    <p>Proportional share of Bus, Walking, Rickshaw &amp; RideShare</p>
                  </div>
                  <span className="chart-mini-pill">Donut Chart</span>
                </div>
                <div className="chart-container donut-wrap" style={{ height: 290 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={donutData}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="48%"
                        innerRadius={70}
                        outerRadius={105}
                        paddingAngle={4}
                        stroke="none"
                      >
                        {donutData.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(val, name) => [`${val} citizens (${pctOf(val)}%)`, name]} />
                      <Legend verticalAlign="bottom" height={32} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="donut-center-label">
                    <strong>{totalPop}</strong>
                    <span>Citizens</span>
                  </div>
                </div>
              </div>

              {/* 3. Scatter Plot: Monthly Income vs Daily Commute Cost (All 200 Citizens) */}
              <div className="premium-chart-card">
                <div className="chart-card-head">
                  <div>
                    <h4>Income vs. Daily Commute Cost (200 Citizens)</h4>
                    <p>Each dot represents one citizen colored by active transport mode</p>
                  </div>
                  <span className="chart-mini-pill">Scatter Plot</span>
                </div>
                <div className="chart-container" style={{ height: 300 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <ScatterChart margin={{ top: 12, right: 16, bottom: 8, left: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis
                        type="number"
                        dataKey="income"
                        name="Monthly Income"
                        unit="k"
                        tick={{ fontSize: 12, fill: "#475569" }}
                      />
                      <YAxis
                        type="number"
                        dataKey="dailyCost"
                        name="Daily Cost"
                        unit=" Rs"
                        tick={{ fontSize: 12, fill: "#475569" }}
                      />
                      <ZAxis type="number" dataKey="budget" range={[45, 130]} name="Daily Budget" />
                      <Tooltip
                        cursor={{ strokeDasharray: "3 3" }}
                        content={({ active, payload }) => {
                          if (!active || !payload?.length) return null;
                          const pt = payload[0].payload;
                          return (
                            <div className="custom-scatter-tooltip">
                              <strong>{pt.name} ({pt.occupation})</strong>
                              <div>Mode: <span>{pt.mode}</span></div>
                              <div>Income: <span>Rs. {pt.rawIncome.toLocaleString()}/mo</span></div>
                              <div>Daily Cost: <span>Rs. {pt.dailyCost}</span> · Budget: <span>Rs. {pt.budget}</span></div>
                            </div>
                          );
                        }}
                      />
                      <Legend />
                      <Scatter name="Bus" data={scatterByMode.Bus} fill="#2E3A2F" fillOpacity={0.82} />
                      <Scatter name="Walking" data={scatterByMode.Walking} fill="#6B7F5B" fillOpacity={0.86} />
                      <Scatter name="Rickshaw" data={scatterByMode.Rickshaw} fill="#C96F4F" fillOpacity={0.86} />
                      <Scatter name="RideShare" data={scatterByMode.RideShare} fill="#B8A286" fillOpacity={0.86} />
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* 4. Income Bracket Budget vs Cost Equity Chart */}
              <div className="premium-chart-card">
                <div className="chart-card-head">
                  <div>
                    <h4>Income Bracket Affordability Equity</h4>
                    <p>Comparing Avg Daily Budget vs. Avg Daily Cost by income group</p>
                  </div>
                  <span className="chart-mini-pill">Group Equity</span>
                </div>
                <div className="chart-container" style={{ height: 300 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={incomeBracketData} barGap={8}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                      <XAxis dataKey="group" tick={{ fontSize: 12, fill: "#475569" }} />
                      <YAxis tick={{ fontSize: 12, fill: "#475569" }} unit=" Rs" />
                      <Tooltip formatter={(val) => `Rs. ${val}`} />
                      <Legend />
                      <Bar dataKey="avgBudget" name="Avg Daily Budget" fill="#10b981" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="avgDailyCost" name="Avg Daily Cost" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <p className="chart-note">
              All citizen profiles, ML predictions, and bilingual AI reactions are
              synthetically simulated for controlled urban-policy experimentation.
            </p>

          </div>
        </section>
        )}

        {/* ================= EXPERIMENTS TAB ================= */}
        {activeTab === "experiments" && (
        <section className="content-section" id="experiments-section">

          <div className="section-heading policy-section-heading">
            <div>
              <span className="section-eyebrow">
                EXPERIMENTAL EVALUATION
              </span>

              <h2>Self-Improvement &amp; CSP Experiments</h2>

              <p>
                Compare Baseline Agent (Exp 1), Self-Improved Agent (Exp 2), and
                CSP Safety Gate Disabled (Exp 3).
              </p>
            </div>

            <div className="experiment-action-btns">
              <button
                type="button"
                className="apply-btn"
                onClick={handleRunImprovement}
                disabled={!backendOnline || isRunningImprovement}
              >
                <Sparkles size={16} />
                {isRunningImprovement ? "Running Loop..." : "Run Self-Improvement"}
              </button>

              <button
                type="button"
                className="reset-btn"
                onClick={handleRunCspExperiment}
                disabled={!backendOnline || isRunningCspExp}
              >
                <FlaskConical size={16} />
                {isRunningCspExp ? "Running CSP..." : "Run CSP ON vs OFF"}
              </button>
            </div>
          </div>

          {experimentChartData.length > 0 && (
            <div className="premium-chart-card" style={{ marginBottom: 20 }}>
              <div className="chart-card-head">
                <div>
                  <h4>Experiment Benchmark: Utility Score vs. CSP Violations</h4>
                  <p>Higher Utility + Zero CSP Violations proves self-improvement effectiveness</p>
                </div>
                <span className="chart-mini-pill">Comparison</span>
              </div>
              <div style={{ width: "100%", height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={experimentChartData} barGap={10}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#475569" }} />
                    <YAxis tick={{ fontSize: 12, fill: "#475569" }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="utility" name="Utility Score (0–100)" fill="#2E3A2F" radius={[8, 8, 0, 0]} />
                    <Bar dataKey="violations" name="CSP Violations" fill="#C96F4F" radius={[8, 8, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div className="experiment-grid">
            {experimentCards.length > 0 ? (
              experimentCards.map((card) => (
                <div key={card.id} className={`experiment-card exp-${card.tone}`}>
                  <div className="experiment-card-top">
                    <h4>{card.title}</h4>
                    <span className="exp-badge">{card.badge}</span>
                  </div>
                  <div className="experiment-stats">
                    <div>
                      <span>Utility Score</span>
                      <strong>{card.utility}</strong>
                    </div>
                    <div>
                      <span>CSP Violations</span>
                      <strong>{card.violations}</strong>
                    </div>
                    <div>
                      <span>Avg Daily Cost</span>
                      <strong>
                        {typeof card.avgDaily === "number" ? `Rs. ${card.avgDaily.toFixed(2)}` : card.avgDaily}
                      </strong>
                    </div>
                    <div>
                      <span>Budget Exceeded</span>
                      <strong>{card.budgetExceeded}</strong>
                    </div>
                  </div>
                </div>
              ))
            ) : (
              <p className="chart-note">
                Experiment files will appear here once loaded from the backend (`/api/experiment/compare`).
              </p>
            )}
          </div>

          {improvementResult && (
            <div className="csp-feedback-box csp-applied" style={{ marginTop: 16 }}>
              <div className="csp-feedback-header">
                <Sparkles size={17} />
                <strong>Latest Self-Improvement Run:</strong>
                <span>{improvementResult.selection_reason}</span>
              </div>
            </div>
          )}

          {cspExperimentResult?.summary?.differences && (
            <div className="csp-feedback-box csp-rejected" style={{ marginTop: 16 }}>
              <div className="csp-feedback-header">
                <FlaskConical size={17} />
                <strong>CSP ON vs CSP OFF Summary ({cspExperimentResult.summary.engine}):</strong>
              </div>
              <ul className="csp-detail-list">
                {cspExperimentResult.summary.differences.map((line, i) => (
                  <li key={i}>{line}</li>
                ))}
              </ul>
            </div>
          )}

        </section>
        )}

        {/* FOOTER */}

        <footer className="footer">
          <p>
            The Policy City © 2026 · 3D AI-Based Urban Policy Simulation (Synthetic Data)
          </p>

          <span>
            {backendOnline
              ? "Connected: FastAPI + Scikit-learn ML + AI Agents + CSP Gate"
              : "Offline Demo Mode"}
          </span>
        </footer>

      </main>
    </div>
  );
}

export default App;
