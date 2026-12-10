#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <numeric>
#include <string>
#include <vector>

using namespace std;

struct TopicItem {
    string name;
    int freqWeight;    // 1 = Low, 2 = Medium, 3 = High
    int confidence;    // 0 to 100
    int urgencyScore;
    int allocatedMins;
};

int main() {
    ifstream inFile("engine_input.txt");
    if (!inFile.is_open()) {
        cerr << "Error: engine_input.txt open nahi ho saki." << endl;
        return 1;
    }

    int totalMinutes = 0;
    int n = 0;
    if (!(inFile >> totalMinutes >> n) || totalMinutes < 0 || n < 0) {
        cerr << "Error: invalid header in engine_input.txt." << endl;
        return 1;
    }

    vector<TopicItem> topics;
    topics.reserve(n);

    for (int i = 0; i < n; ++i) {
        TopicItem item;
        if (!getline(inFile >> ws, item.name) || !(inFile >> item.freqWeight >> item.confidence)) {
            cerr << "Error: input file adhoori hai (topic " << i + 1 << ")." << endl;
            return 1;
        }

        if (item.name.empty()) {
            cerr << "Error: khali topic name mila (topic " << i + 1 << ")." << endl;
            return 1;
        }

        item.freqWeight = max(1, min(3, item.freqWeight));
        item.confidence = max(0, min(100, item.confidence));
        int gap = 100 - item.confidence;
        item.urgencyScore = item.freqWeight * gap;
        item.allocatedMins = 0;
        topics.push_back(item);
    }

    int totalUrgency = 0;
    double weightedReadinessSum = 0.0;
    double totalWeightSum = 0.0;

    for (const auto& t : topics) {
        totalUrgency += t.urgencyScore;
        weightedReadinessSum += (double)t.confidence * (double)t.freqWeight;
        totalWeightSum += (double)t.freqWeight;
    }

    // Largest-remainder method so allocated minutes always sum to totalMinutes
    if (!topics.empty() && totalMinutes > 0) {
        if (totalUrgency > 0) {
            vector<double> exact(topics.size(), 0.0);
            int used = 0;

            for (size_t i = 0; i < topics.size(); ++i) {
                exact[i] = ((double)topics[i].urgencyScore / (double)totalUrgency) * (double)totalMinutes;
                topics[i].allocatedMins = (int)floor(exact[i]);
                used += topics[i].allocatedMins;
            }

            vector<size_t> order(topics.size());
            iota(order.begin(), order.end(), 0);
            sort(order.begin(), order.end(), [&](size_t a, size_t b) {
                double remA = exact[a] - floor(exact[a]);
                double remB = exact[b] - floor(exact[b]);
                if (fabs(remA - remB) > 1e-9) return remA > remB;
                if (topics[a].urgencyScore != topics[b].urgencyScore)
                    return topics[a].urgencyScore > topics[b].urgencyScore;
                return a < b;
            });

            int remainder = totalMinutes - used;
            for (int k = 0; k < remainder && k < (int)order.size(); ++k) {
                topics[order[k]].allocatedMins++;
            }
        } else {
            // Sab topics 100% confident hon to equal distribute karo
            int baseMins = totalMinutes / (int)topics.size();
            int rem = totalMinutes % (int)topics.size();
            for (size_t i = 0; i < topics.size(); ++i) {
                topics[i].allocatedMins = baseMins + ((int)i < rem ? 1 : 0);
            }
        }
    }

    sort(topics.begin(), topics.end(), [](const TopicItem& a, const TopicItem& b) {
        if (a.urgencyScore != b.urgencyScore) return a.urgencyScore > b.urgencyScore;
        if (a.freqWeight != b.freqWeight) return a.freqWeight > b.freqWeight;
        return a.confidence < b.confidence;
    });

    int readiness = 0;
    if (totalWeightSum > 0.0) {
        readiness = (int)round(weightedReadinessSum / totalWeightSum);
    }
    readiness = max(0, min(100, readiness));

    ofstream outFile("engine_output.txt");
    if (!outFile.is_open()) {
        cerr << "Error: engine_output.txt create nahi ho saki." << endl;
        return 1;
    }

    outFile << "READINESS|" << readiness << "\n";
    for (size_t i = 0; i < topics.size(); ++i) {
        string freqLabel = "Low";
        if (topics[i].freqWeight == 3) freqLabel = "High";
        else if (topics[i].freqWeight == 2) freqLabel = "Medium";

        outFile << (i + 1) << "|"
                << topics[i].name << "|"
                << freqLabel << "|"
                << topics[i].confidence << "|"
                << topics[i].urgencyScore << "|"
                << topics[i].allocatedMins << "\n";
    }

    return 0;
}