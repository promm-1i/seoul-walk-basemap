# seoul-walk-basemap

오픈스트리트맵으로 만든 서울 바탕 지도와 걷는 길 자료입니다. 인터넷 없이 쓰는 앱에 그대로 담을 수 있는 크기입니다. 파일은 [Releases](../../releases/latest)에서 무료로 받습니다.

Offline vector basemap and walking network of Seoul, made from OpenStreetMap. Free to download from [Releases](../../releases/latest) under the ODbL.

| 파일 | 내용 | 크기 |
|---|---|---|
| `seoul.pmtiles` | 바탕 지도. 벡터 조각(MVT), 확대 8~14, 서울 경계에서 2km 밖까지 | 15.0MB |
| `seoul-walk.zip` | 걷는 길 조각 99개(확대 13), 길 이름 `names.bin`, 걸어서 건너지 못하는 것 `.wall` 99개 | 7.6MB |

## 출처와 사용 조건

- © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). 두 파일 모두 [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/)입니다([원문](licenses/ODbL-1.0.txt)). 2026-11-20 자료이고 [Geofabrik](https://download.geofabrik.de/asia/south-korea.html)의 대한민국 파일에서 뽑았습니다.
- 오픈스트리트맵에 없는 건물: Qian Shi, et al. *A First High-quality Vector Data of Buildings in East Asian Countries Based on a Comprehensive Large-scale Mapping Framework*. Zenodo, 22 July 2023, [doi:10.5281/zenodo.8174931](https://doi.org/10.5281/zenodo.8174931). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 모양을 단순하게 하고 겹치는 것을 뺐습니다(Modified).
- 위 건물과 일부 높이는 [Overture Maps Foundation](https://overturemaps.org)의 2026-12-16 판에서 받았습니다.
- 지하철역 자리: 서울특별시 역사마스터 정보, [서울 열린데이터광장 OA-21232](https://data.seoul.go.kr/dataList/OA-21232/S/1/datasetView.do)(이용허락범위 제한 없음). 비어 있는 역 이름은 Wikidata(CC0)로 채웠습니다.

이 자료를 쓰는 화면에는 `© OpenStreetMap contributors`와 위 건물 출처를 적어야 합니다. 고친 자료를 나누어 줄 때는 같은 ODbL로 내놓아야 합니다.

## 바탕 지도의 층

| 층 | 속성 |
|---|---|
| `land` | `k` park, wood, grass, farm, garden, pitch, playground, golf_course, school, hosp, comm, ind |
| `water`, `stream` | `stream`의 `k` river, stream, canal |
| `road` | `k` 3 큰길, 2 가운데, 1 골목, 0 걷는 길. `s`=1 이면도로 |
| `rail` | `k` r 철도, s 지하철. `u`=1 땅속 |
| `building` | `h` 높이(m). 모르면 없음 |
| `roadname`, `parkname`, `station`, `place`, `poi` | 이름 `n` 한국어, `en`, `ja`, `zs` 간체, `zt` 번체. `poi`의 `r`은 작을수록 먼저 |

## 걷는 길 조각

`{x}_{y}.bwt`는 zlib으로 압축돼 있습니다. 풀면 다음 차례입니다. varint는 7비트씩 작은 자리부터, 부호 있는 값은 zigzag입니다.

1. `BWT1`, 확대·x·y(각 int32, little endian)
2. 점 수(varint), 점마다 위도·경도의 앞 점과의 차이(zigzag varint, 1e-7도). 첫 점은 조각의 남서쪽 모서리에서 잰 차이
3. 줄 수(varint), 줄마다 종류 1바이트, 점 수(varint), 점 번호의 앞 번호와의 차이(zigzag varint)

종류의 아래 6비트: 0 primary, 1 secondary, 2 tertiary, 3 residential, 4 unclassified, 5 living_street, 6 road, 7 service, 8 footway, 9 path, 10 pedestrian, 11 steps, 12 cycleway, 13 track. `0x80` 보도 없음, `0x40` 자전거 금지.

`motorway`, `trunk`, `foot=no`, `access=private`나 `no`(걷기가 허락된 곳은 남김), 넓이로 그린 길, 500m가 안 되는 외딴 길은 뺐습니다. 조각 경계의 점은 양쪽 조각에 같은 좌표로 들어 있어 그대로 이으면 됩니다.

`names.bin`은 조각마다 줄 순서대로 길 이름 번호와 표시를 적은 파일입니다. 꼴은 [`scripts/build_walk.py`](scripts/build_walk.py) 맨 위에 있습니다.

`{x}_{y}.wall`은 담, 철길, 물, 큰 찻길, 건물처럼 걸어서 건너지 못하는 것입니다. 꼴은 [`scripts/build_walls.py`](scripts/build_walls.py) 맨 위에 있습니다.

## 만드는 방법

Python 3.11, numpy, shapely 2. 메모리는 4GB쯤 씁니다.

```sh
cd scripts && mkdir -p work
python extract.py south-korea.osm.pbf     # 서울 둘레만 work/osm.pkl 로
# Releases 의 seoul.pmtiles 를 이 폴더에 둔다. 받을 건물 조각의 목록으로 쓴다
python ovget.py go                        # 건물 조각 내려받기
python layers.py                          # 층 나누기
python tiles.py                           # seoul.pmtiles
python build_walk.py <조각 폴더> work/osm.pkl walk   # 걷는 길에 이름 붙이기
python build_walls.py work/osm.pkl walk toilets.tsv    # 건너지 못하는 것
```

`toilets.tsv`는 길을 잴 도착점 목록입니다. 탭으로 나눈 다섯째 칸이 경도, 여섯째 칸이 위도, 일곱째 칸이 종류(`metro`는 지하철역)입니다.

`seoul.pmtiles`는 위 차례로 만든 뒤 이름표에서 가게나 장소의 이름이 아닌 글을 뺀 것입니다.

`names.json`은 역·동의 네 언어 이름과 길·공원 이름의 로마자(국어의 로마자 표기법)입니다.
