// Fichas de exemplo, usadas quando o banco não tem nenhuma rotina válida (igual a server/rotinas_exemplo.json;
// o teste confere).
export const ROTINAS_EXEMPLO = [
  {
    "id": "ficha-iniciante",
    "nome": "Ficha iniciante (ABC), exemplo",
    "treinos": [
      {
        "nome": "A",
        "exercicios": [
          {
            "ordem": 1,
            "nome": "Supino",
            "maquina": 1,
            "substitutas": [],
            "ordem_fixa": true
          },
          {
            "ordem": 2,
            "nome": "Puxada",
            "maquina": 2,
            "substitutas": [],
            "ordem_fixa": false
          },
          {
            "ordem": 3,
            "nome": "Rosca direta",
            "maquina": null,
            "substitutas": [],
            "ordem_fixa": false
          }
        ]
      },
      {
        "nome": "B",
        "exercicios": [
          {
            "ordem": 1,
            "nome": "Leg press",
            "maquina": 2,
            "substitutas": [
              1
            ],
            "ordem_fixa": true
          },
          {
            "ordem": 2,
            "nome": "Extensora",
            "maquina": 1,
            "substitutas": [
              2
            ],
            "ordem_fixa": false
          }
        ]
      }
    ]
  },
  {
    "id": "ficha-circuito",
    "nome": "Circuito nas duas máquinas, exemplo",
    "treinos": [
      {
        "nome": "A",
        "exercicios": [
          {
            "ordem": 1,
            "nome": "Máquina 1",
            "maquina": 1,
            "substitutas": [],
            "ordem_fixa": false
          },
          {
            "ordem": 2,
            "nome": "Máquina 2",
            "maquina": 2,
            "substitutas": [],
            "ordem_fixa": false
          }
        ]
      }
    ]
  }
];
