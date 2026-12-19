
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
        child.castShadow = true;
        child.receiveShadow = true;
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

/* =====================================================
   BUILDINGS
===================================================== */

function CityBuilding({
  position,
  width = 10,
  depth = 10,
  height = 20,
  color = "#aeb9c5",
  glass = "#263d50",
  style = 0
}) {
  const windows = [];
  const columns = Math.max(2, Math.floor(width / 1.4));
  const rows = Math.max(2, Math.floor(height / 2.2));

  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < columns; col++) {
      const x = -width / 2 + ((col + 0.5) * width) / columns;
      const y = 1.4 + row * ((height - 2) / rows);
      const windowWidth = (width / columns) * 0.68;

      windows.push(
        <mesh key={`front-${row}-${col}`} position={[x, y, depth / 2 + 0.035]}>
          <planeGeometry args={[windowWidth, 1.15]} />
          <meshStandardMaterial color={glass} metalness={0.55} roughness={0.22} />
        </mesh>
      );

      windows.push(
        <mesh
          key={`back-${row}-${col}`}
          position={[x, y, -depth / 2 - 0.035]}
          rotation={[0, Math.PI, 0]}
        >
          <planeGeometry args={[windowWidth, 1.15]} />
          <meshStandardMaterial color={glass} metalness={0.55} roughness={0.22} />
        </mesh>
      );
    }
  }

  const sideColumns = Math.max(2, Math.floor(depth / 1.5));

  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < sideColumns; col++) {
      const z = -depth / 2 + ((col + 0.5) * depth) / sideColumns;
      const y = 1.4 + row * ((height - 2) / rows);
      const windowWidth = (depth / sideColumns) * 0.68;

      windows.push(
        <mesh
          key={`right-${row}-${col}`}
          position={[width / 2 + 0.035, y, z]}
          rotation={[0, Math.PI / 2, 0]}
        >
          <planeGeometry args={[windowWidth, 1.15]} />
          <meshStandardMaterial color={glass} metalness={0.55} />
        </mesh>
      );

      windows.push(
        <mesh
          key={`left-${row}-${col}`}
          position={[-width / 2 - 0.035, y, z]}
          rotation={[0, -Math.PI / 2, 0]}
        >
          <planeGeometry args={[windowWidth, 1.15]} />
          <meshStandardMaterial color={glass} metalness={0.55} />
        </mesh>
      );
    }
  }

  return (
    <group position={position}>
      <mesh position={[0, height / 2, 0]} castShadow receiveShadow>
        <boxGeometry args={[width, height, depth]} />
        <meshStandardMaterial
          color={color}
          roughness={style === 1 ? 0.3 : 0.7}
          metalness={style === 1 ? 0.45 : 0.12}
        />
      </mesh>

      <mesh position={[0, 1, 0]} castShadow>
        <boxGeometry args={[width + 0.35, 2, depth + 0.35]} />
        <meshStandardMaterial color="#68747c" />
      </mesh>

      {windows}

      <mesh position={[0, height + 0.35, 0]}>
        <boxGeometry args={[width * 0.55, 0.7, depth * 0.55]} />
        <meshStandardMaterial color="#626e77" />
      </mesh>

      <mesh position={[width * 0.25, height + 1, depth * 0.2]}>
        <boxGeometry args={[1.1, 0.65, 1.1]} />
        <meshStandardMaterial color="#747d83" />
      </mesh>
    </group>
  );
}

/* =====================================================
   TREES AND GREEN SPACES
===================================================== */

function RealisticTree({ position, scale = 1 }) {
  return (
    <group position={position} scale={scale}>
      <mesh position={[0, 1.8, 0]} castShadow>
        <cylinderGeometry args={[0.16, 0.27, 3.6, 12]} />
        <meshStandardMaterial color="#57402e" />
      </mesh>

      <mesh position={[0, 4, 0]} castShadow>
        <icosahedronGeometry args={[1.55, 2]} />
        <meshStandardMaterial color="#345a40" roughness={1} />
      </mesh>

      <mesh position={[0.65, 4.35, 0.2]}>
        <icosahedronGeometry args={[1.05, 2]} />
        <meshStandardMaterial color="#416b49" roughness={1} />
      </mesh>

      <mesh position={[-0.65, 4.25, -0.15]}>
        <icosahedronGeometry args={[1.1, 2]} />
        <meshStandardMaterial color="#294d38" roughness={1} />
      </mesh>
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
   COMPLETE CITY SCENE
===================================================== */

function CityScene() {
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
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-left={-85}
        shadow-camera-right={85}
        shadow-camera-top={85}
        shadow-camera-bottom={-85}
        shadow-bias={-0.0002}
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

      {vehicleData.map((vehicle, index) => (
        <TrafficVehicle
          key={index}
          url={vehicle.type === "bus" ? "/models/bus.glb" : "/models/car.glb"}
          startX={vehicle.startX}
          lane={vehicle.lane}
          speed={vehicle.speed}
          height={vehicle.height}
        />
      ))}

      <OrbitControls
        makeDefault
        enableDamping
        dampingFactor={0.06}
        enablePan
        enableZoom
        minDistance={25}
        maxDistance={115}
        maxPolarAngle={Math.PI / 2.08}
        target={[0, 5, 0]}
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
  {
    id: 1,
    name: "Public Bus Fare",
    category: "Transportation",
    description:
      "Adjust the one-way public bus ticket price (daily return commute = fare × 2).",
    value: 50,
    originalValue: 50,
    unit: "Rs.",
    min: 10,
    max: 200,
    step: 5
  }
];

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
    } catch {
      setSelectedProfile(null);
    } finally {
      setLoadingProfile(false);
    }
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

  const updateSelectedValue = (value) => {
    const numberValue = Number(value);
    if (!Number.isFinite(numberValue)) return;

    setPolicies((previous) =>
      previous.map((policy) =>
        policy.id === selectedPolicyId
          ? { ...policy, value: numberValue }
          : policy
      )
    );
  };

  /* APPLY POLICY (LIVE FASTAPI ML + CSP GATE) */

  const applyPolicy = async () => {
    if (!selectedPolicy || isApplying) return;

    const value = Number(selectedPolicy.value);
    if (!Number.isFinite(value) || value < selectedPolicy.min) {
      setStatus("Please enter a valid policy value.");
      return;
    }
    if (value > selectedPolicy.max) {
      setStatus(`Value cannot be greater than ${selectedPolicy.max}.`);
      return;
    }

    if (selectedPolicy.id === 1 && backendOnline) {
      const oldFare = Number(simResults?.current_fare ?? appliedValues[1] ?? 50);
      setIsApplying(true);
      setStatus(
        `Evaluating bus fare Rs. ${oldFare} → Rs. ${value} with ML models & CSP Safety Gate...`
      );
      try {
        const res = await applyBusFarePolicy(oldFare, value);
        setLastPolicyResponse(res);

        const [updatedSim, updatedCitizens] = await Promise.all([
          fetchSimulationResults(),
          fetchCitizens()
        ]);
        setSimResults(updatedSim);
        setCitizens(updatedCitizens);
        setSimulationCount(updatedSim?.policies_applied ?? simulationCount + 1);
        setAppliedValues((prev) => ({ ...prev, 1: res.current_fare }));

        if (selectedCitizenId != null) {
          loadSelectedProfile(selectedCitizenId, true);
        }

        if (res.status === "rejected") {
          setStatus(
            `CSP Gate BLOCKED Rs. ${oldFare} → Rs. ${value}: ${res.message} (${res.csp_detected} violation(s) detected).`
          );
        } else {
          setStatus(
            `Applied (${res.engine}): ${res.message} CSP violations: ${res.csp_violations}.`
          );
        }
      } catch (err) {
        setStatus(`Policy request failed: ${err.message}`);
      } finally {
        setIsApplying(false);
      }
      return;
    }

    // Fallback or user-created custom policy preview
    setAppliedValues((previous) => ({
      ...previous,
      [selectedPolicyId]: value
    }));
    setSimulationCount((count) => count + 1);
    setStatus(
      selectedPolicy.id === 1
        ? `"${selectedPolicy.name}" applied in offline demo mode.`
        : `"${selectedPolicy.name}" saved in frontend preview (live backend currently simulates bus_fare).`
    );
  };

  /* RESET POLICY */

  const resetPolicy = async () => {
    if (!selectedPolicy || isApplying) return;

    if (selectedPolicy.id === 1 && backendOnline) {
      setIsApplying(true);
      setStatus("Resetting city simulation to baseline fare...");
      try {
        const sim = await resetSimulation(false);
        const updatedCitizens = await fetchCitizens();
        setSimResults(sim);
        setCitizens(updatedCitizens);
        setLastPolicyResponse(null);
        setSimulationCount(sim?.policies_applied ?? 0);
        const baseFare = sim?.baseline_fare ?? 50;
        setPolicies((previous) =>
          previous.map((policy) =>
            policy.id === 1 ? { ...policy, value: baseFare } : policy
          )
        );
        setAppliedValues((previous) => ({ ...previous, 1: baseFare }));
        if (selectedCitizenId != null) {
          loadSelectedProfile(selectedCitizenId, true);
        }
        setStatus(`City simulation reset to baseline fare (Rs. ${baseFare}).`);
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
          <a href="#dashboard" className="nav-item">
            <LayoutDashboard size={19} />
            Dashboard
          </a>

          <a href="#city-section" className="nav-item">
            <Building2 size={19} />
            3D City
          </a>

          <a href="#policy-section" className="nav-item">
            <SlidersHorizontal size={19} />
            Policy Control
          </a>

          <a href="#citizens-section" className="nav-item">
            <Users size={19} />
            Citizens
          </a>

          <a href="#impact-section" className="nav-item">
            <ChartNoAxesCombined size={19} />
            Impact Analysis
          </a>

          <a href="#experiments-section" className="nav-item">
            <FlaskConical size={19} />
            Experiments
          </a>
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
              URBAN MANAGEMENT SYSTEM
            </p>
            <h1>City Dashboard</h1>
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

        {/* STATISTICS */}

        <section className="stats-grid">

          <div className="stat-card purple-stat">
            <div className="stat-top">
              <span>Total Citizens</span>
              <Users size={22} />
            </div>
            <h2>{health?.total_citizens ?? citizens.length}</h2>
            <p>{backendOnline ? "Synthetic citizens loaded" : "Demo profiles"}</p>
          </div>

          <div className="stat-card blue-stat">
            <div className="stat-top">
              <span>Current Bus Fare</span>
              <Bus size={22} />
            </div>
            <h2>Rs. {appliedBusFare}</h2>
            <p>One-way (Rs. {appliedBusFare * 2}/day) · {buildingCount} 3D buildings</p>
          </div>

          <div className="stat-card orange-stat">
            <div className="stat-top">
              <span>Active Bus Users</span>
              <CarFront size={22} />
            </div>
            <h2>{simResults?.bus_users ?? vehicleCount}</h2>
            <p>
              Walk: {simResults?.walking_users ?? 0} · Rickshaw: {simResults?.rickshaw_users ?? 0}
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

        {/* 3D CITY */}

        <section className="city-section" id="city-section">

          <div className="section-heading">
            <div>
              <span className="section-eyebrow">
                LIVE CITY ENVIRONMENT
              </span>

              <h2>Explore Your Smart City</h2>

              <p>
                Explore an expanded urban environment with buildings,
                roads, traffic, and green spaces.
              </p>
            </div>

            <div className="live-label">
              <span></span>
              3D ENVIRONMENT
            </div>
          </div>

          <div className="city-panel">
            <div className="city-canvas">
              <Canvas
                shadows
                camera={{ position: [48, 43, 58], fov: 42 }}
                dpr={[1, 1.5]}
                gl={{
                  antialias: true,
                  toneMapping: THREE.ACESFilmicToneMapping
                }}
              >
                <Suspense fallback={<CityLoading />}>
                  <CityScene />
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
                  <i className="legend-bus"></i>
                  Bus ({simResults?.bus_users ?? "—"})
                </span>

                <span>
                  <i className="legend-car"></i>
                  Walk ({simResults?.walking_users ?? "—"}) · Rickshaw ({simResults?.rickshaw_users ?? "—"})
                </span>

                <span>
                  <i className="legend-building"></i>
                  Buildings ({buildingCount})
                </span>
              </div>
            </div>
          </div>

          <p className="city-instruction">
            <strong>3D Controls:</strong> Drag to rotate · Scroll to zoom ·
            Right-click to move
          </p>

        </section>

        {/* POLICY CONTROL */}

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
                <h3>Your Policies</h3>
                <p>Select a policy to adjust and test it.</p>
              </div>

              <span className="policy-count">
                {policies.length}{" "}
                {policies.length === 1 ? "Policy" : "Policies"}
              </span>
            </div>

            <div className="policy-list">

              {policies.map((policy) => {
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
                        <span>{policy.category}</span>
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

                  <h2>
                    {selectedPolicy.unit ? `${selectedPolicy.unit} ` : ""}
                    {selectedValue}
                  </h2>
                </div>

                {selectedPolicy.id === 1 ? (
                  <>
                    <input
                      type="range"
                      min={selectedPolicy.min}
                      max={selectedPolicy.max}
                      step={selectedPolicy.step}
                      value={selectedValue}
                      onChange={(e) =>
                        updateSelectedValue(e.target.value)
                      }
                      className="fare-slider"
                    />

                    <div className="slider-labels">
                      <span>Rs. 10</span>
                      <span>Rs. 200</span>
                    </div>
                  </>
                ) : (
                  <label className="policy-value-label">
                    Adjust policy value

                    <input
                      type="number"
                      min={selectedPolicy.min}
                      max={selectedPolicy.max}
                      step={selectedPolicy.step}
                      value={selectedValue}
                      onChange={(e) =>
                        updateSelectedValue(e.target.value)
                      }
                    />
                  </label>
                )}

                <div className="fare-comparison">

                  <div>
                    <span>Previous applied value</span>

                    <strong>
                      {hasBeenApplied
                        ? `${selectedPolicy.unit || ""} ${appliedValue}`
                        : "Not applied yet"}
                    </strong>
                  </div>

                  <div>
                    <span>New selected value</span>

                    <strong>
                      {selectedPolicy.unit
                        ? `${selectedPolicy.unit} `
                        : ""}
                      {selectedValue}
                    </strong>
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

                {lastPolicyResponse && selectedPolicy.id === 1 && (
                  <div
                    className={`csp-feedback-box ${
                      lastPolicyResponse.status === "rejected" ? "csp-rejected" : "csp-applied"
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

        {/* CITIZEN PROFILES */}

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
                        Sentiment: {selectedCitizen.reaction.sentiment || "neutral"} · Source:{" "}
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

        {/* IMPACT ANALYSIS */}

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

            <div className="chart-container">

              <ResponsiveContainer width="100%" height="100%">

                <BarChart data={impactData} barGap={8}>

                  <CartesianGrid strokeDasharray="3 3" vertical={false} />

                  <XAxis dataKey="group" />
                  <YAxis />
                  <Tooltip />
                  <Legend />

                  <Bar
                    dataKey="before"
                    name={`Baseline (Rs. ${baselineBusFare})`}
                    fill="#9c8be8"
                    radius={[6, 6, 0, 0]}
                  />

                  <Bar
                    dataKey="after"
                    name={
                      lastPolicyResponse?.status === "rejected"
                        ? `Proposed Rs. ${lastPolicyResponse.new_fare} (Blocked by CSP)`
                        : `Current (Rs. ${appliedBusFare})`
                    }
                    fill="#f29a72"
                    radius={[6, 6, 0, 0]}
                  />

                </BarChart>

              </ResponsiveContainer>

            </div>

            <p className="chart-note">
              All citizen profiles, ML predictions, and bilingual AI reactions are
              synthetically simulated for controlled urban-policy experimentation.
            </p>

          </div>
        </section>

        {/* EXPERIMENT COMPARISON & SELF-IMPROVEMENT */}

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
