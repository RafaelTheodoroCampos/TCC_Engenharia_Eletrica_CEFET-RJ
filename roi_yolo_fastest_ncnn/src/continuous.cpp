#include "YoloDet.h"
#include <fstream>
#include <sstream>
#include <iomanip>
#include <chrono>
#include <csignal>

static volatile bool g_stop = false;
void handleSignal(int) { g_stop = true; }

std::vector<std::string> loadNames(const std::string& path) {
    std::vector<std::string> names;
    std::ifstream f(path);
    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty()) names.push_back(line);
    }
    return names;
}

int main(int argc, char** argv) {
    if (argc < 6) {
        printf("uso: %s <param> <bin> <names> <stream_url> <duracao_segundos>\n", argv[0]);
        return 1;
    }
    const char* paramPath = argv[1];
    const char* binPath = argv[2];
    std::string namesPath = argv[3];
    std::string streamUrl = argv[4];
    int durationSec = atoi(argv[5]);

    signal(SIGINT, handleSignal);
    signal(SIGTERM, handleSignal);

    std::vector<std::string> names = loadNames(namesPath);

    YoloDet api;
    api.init(paramPath, binPath);

    cv::VideoCapture cap(streamUrl);
    if (!cap.isOpened()) {
        printf("ERRO: nao consegui abrir o stream %s\n", streamUrl.c_str());
        return 1;
    }
    printf("Stream aberto: %s\n", streamUrl.c_str());

    auto startTime = std::chrono::steady_clock::now();
    int frameCount = 0;
    cv::Mat frame;
    std::vector<TargetBox> output;

    while (!g_stop) {
        double elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - startTime).count();
        if (elapsed > durationSec) break;

        cap >> frame;
        if (frame.empty()) {
            printf("frame vazio, tentando de novo...\n");
            continue;
        }
        frameCount++;

        auto t0 = std::chrono::high_resolution_clock::now();
        api.detect(frame, output);
        auto t1 = std::chrono::high_resolution_clock::now();
        double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();

        printf("[frame %d | t=%.1fs] deteccao: %.1fms (%.2f FPS) | %d caixa(s)\n",
               frameCount, elapsed, ms, 1000.0 / ms, (int)output.size());

        for (size_t i = 0; i < output.size(); i++) {
            std::string label = (output[i].cate >= 0 && output[i].cate < (int)names.size())
                                     ? names[output[i].cate] : "desconhecido";
            printf("    -> classe=%s score=%.3f bbox=(%d,%d)-(%d,%d)\n",
                   label.c_str(), output[i].score,
                   output[i].x1, output[i].y1, output[i].x2, output[i].y2);

            cv::rectangle(frame, cv::Point(output[i].x1, output[i].y1),
                          cv::Point(output[i].x2, output[i].y2), cv::Scalar(0, 255, 0), 2);
            std::ostringstream oss;
            oss << label << " " << std::fixed << std::setprecision(2) << output[i].score;
            cv::putText(frame, oss.str(), cv::Point(output[i].x1, std::max(0, output[i].y1 - 8)),
                        cv::FONT_HERSHEY_SIMPLEX, 0.5, cv::Scalar(0, 0, 255), 1);
        }

        cv::imwrite("live_result.jpg", frame);
    }

    printf("\nEncerrado. Total de frames processados: %d\n", frameCount);
    return 0;
}
